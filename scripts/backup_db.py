"""Кросплатформний бекап PostgreSQL із контейнера db (Windows, Linux, macOS)."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def _log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def upload_offsite(backup_file: Path, sha_file: Path) -> None:
    s3_bucket = os.environ.get("BACKUP_S3_BUCKET", "").strip()
    if s3_bucket:
        prefix = os.environ.get("BACKUP_S3_PREFIX", "backups").strip("/")
        endpoint = os.environ.get("BACKUP_S3_ENDPOINT", "").strip()
        s3_base = f"s3://{s3_bucket}/{prefix}"
        extra = ["--endpoint-url", endpoint] if endpoint else []
        if shutil.which("aws"):
            for item in (backup_file, sha_file):
                subprocess.run(
                    ["aws", *extra, "s3", "cp", str(item), f"{s3_base}/{item.name}"],
                    check=True,
                )
        else:
            abs_dir = str(backup_file.parent.resolve())
            for item in (backup_file, sha_file):
                subprocess.run(
                    [
                        "docker",
                        "run",
                        "--rm",
                        "-e",
                        "AWS_ACCESS_KEY_ID",
                        "-e",
                        "AWS_SECRET_ACCESS_KEY",
                        "-e",
                        "AWS_DEFAULT_REGION",
                        "-v",
                        f"{abs_dir}:/backups:ro",
                        "amazon/aws-cli",
                        *extra,
                        "s3",
                        "cp",
                        f"/backups/{item.name}",
                        f"{s3_base}/{item.name}",
                    ],
                    check=True,
                )
        _log(f"Вивантажено в S3: {s3_base}/{backup_file.name}")

    remote_dest = os.environ.get("BACKUP_REMOTE_DEST", "").strip()
    if remote_dest:
        port = os.environ.get("BACKUP_SSH_PORT", "22")
        ssh_key = os.environ.get("BACKUP_SSH_KEY", "").strip()
        cmd = ["scp", "-P", port, "-o", "BatchMode=yes"]
        if ssh_key:
            cmd.extend(["-i", ssh_key])
        cmd.extend([str(backup_file), str(sha_file), f"{remote_dest}/"])
        subprocess.run(cmd, check=True)
        _log(f"Вивантажено на віддалений сервер: {remote_dest}/")


def backup_db(backup_dir: Path, keep: int = 7) -> Path:
    if keep < 1:
        raise ValueError("KEEP має бути >= 1")
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_file = backup_dir / f"db_{datetime.now().strftime('%Y-%m-%d_%H%M%S')}.sql.gz"
    _log(f"Створюю бекап: {backup_file}")

    proc = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "db",
            "sh",
            "-c",
            'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
            " --clean --if-exists --no-owner --no-privileges",
        ],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"pg_dump завершився з помилкою: {stderr}")

    with gzip.open(backup_file, "wb") as gz:
        gz.write(proc.stdout)

    # Перевірка цілісності
    with gzip.open(backup_file, "rb") as gz:
        data = gz.read()
    if not data:
        backup_file.unlink(missing_ok=True)
        raise RuntimeError("Бекап порожній")

    digest = sha256_file(backup_file)
    sha_file = Path(f"{backup_file}.sha256")
    sha_file.write_text(f"{digest}  {backup_file.name}\n", encoding="utf-8")
    _log(f"Готово: {backup_file} ({backup_file.stat().st_size} B, sha256={digest[:12]}...)")

    upload_offsite(backup_file, sha_file)

    backups = sorted(
        backup_dir.glob("db_*.sql.gz"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in backups[keep:]:
        old.unlink(missing_ok=True)
        Path(f"{old}.sha256").unlink(missing_ok=True)
        _log(f"Видалено старий бекап: {old}")

    return backup_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Кросплатформний бекап PostgreSQL")
    parser.add_argument("directory", nargs="?", default="./backups", help="Директорія для бекапів")
    parser.add_argument(
        "--keep",
        type=int,
        default=int(os.environ.get("KEEP", "7")),
        help="Скільки останніх копій зберігати",
    )
    args = parser.parse_args(argv)
    try:
        backup_db(Path(args.directory), keep=args.keep)
    except Exception as exc:  # noqa: BLE001
        _log(f"ПОМИЛКА: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
