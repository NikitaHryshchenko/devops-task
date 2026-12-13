"""Кросплатформна перевірка відновлення бекапу в ізольованому контейнері PostgreSQL."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


def _log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")


def find_latest_backup(backups_dir: Path = Path("./backups")) -> Path:
    candidates = sorted(
        backups_dir.glob("db_*.sql.gz"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise FileNotFoundError(f"У '{backups_dir}' не знайдено жодного бекапу db_*.sql.gz.")
    return candidates[0]


def verify_backup(file_path: Path) -> None:
    if not file_path.is_file():
        raise FileNotFoundError(f"Файл '{file_path}' не знайдено.")

    sha_file = Path(f"{file_path}.sha256")
    if sha_file.is_file():
        expected = sha_file.read_text(encoding="utf-8").split()[0]
        actual = hashlib.sha256(file_path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError("Контрольна сума SHA-256 не збігається.")

    with gzip.open(file_path, "rb") as gz:
        sql_bytes = gz.read()
    if not sql_bytes:
        raise ValueError("Бекап порожній.")

    _log(f"Запускаю тимчасовий PostgreSQL для перевірки '{file_path}'...")
    cid = subprocess.check_output(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "-e",
            "POSTGRES_USER=verify",
            "-e",
            "POSTGRES_PASSWORD=verify",
            "-e",
            "POSTGRES_DB=verifydb",
            "postgres:16-alpine",
        ],
        text=True,
    ).strip()

    try:
        for _ in range(30):
            res = subprocess.run(
                [
                    "docker",
                    "exec",
                    "-e",
                    "PGPASSWORD=verify",
                    cid,
                    "psql",
                    "-h",
                    "127.0.0.1",
                    "-U",
                    "verify",
                    "-d",
                    "verifydb",
                    "-tAc",
                    "SELECT 1",
                ],
                capture_output=True,
                check=False,
            )
            if res.returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Тимчасовий PostgreSQL не стартував вчасно.")

        _log("Відновлюю бекап у тимчасову БД...")
        restore = subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                cid,
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-q",
                "-U",
                "verify",
                "-d",
                "verifydb",
            ],
            input=sql_bytes,
            capture_output=True,
            check=False,
        )
        if restore.returncode != 0:
            raise RuntimeError(restore.stderr.decode("utf-8", errors="replace"))

        visits = subprocess.check_output(
            [
                "docker",
                "exec",
                cid,
                "psql",
                "-tAc",
                "SELECT count(*) FROM visits;",
                "-U",
                "verify",
                "-d",
                "verifydb",
            ],
            text=True,
        ).strip()
        rev = subprocess.run(
            [
                "docker",
                "exec",
                cid,
                "psql",
                "-tAc",
                "SELECT version_num FROM alembic_version;",
                "-U",
                "verify",
                "-d",
                "verifydb",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        rev_str = rev.stdout.strip() if rev.returncode == 0 and rev.stdout.strip() else "legacy"
        _log(f"Перевірка успішна: visits={visits}, ревізія Alembic={rev_str}.")
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True, check=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Перевірка відновлення бекапу PostgreSQL")
    parser.add_argument("file", nargs="?", help="Шлях до файлу .sql.gz (за замовч. останній)")
    args = parser.parse_args(argv)
    try:
        target = Path(args.file) if args.file else find_latest_backup()
        verify_backup(target)
    except Exception as exc:  # noqa: BLE001
        _log(f"ПОМИЛКА: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
