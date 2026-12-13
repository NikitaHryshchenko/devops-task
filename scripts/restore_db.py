"""Кросплатформне відновлення PostgreSQL з бекапу (Windows, Linux, macOS)."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def _log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")


def _verify_backup_file(file_path: Path) -> bytes:
    if not file_path.is_file():
        raise FileNotFoundError(f"Файл '{file_path}' не знайдено.")

    sha_file = Path(f"{file_path}.sha256")
    if sha_file.is_file():
        expected = sha_file.read_text(encoding="utf-8").split()[0]
        h = hashlib.sha256()
        with file_path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        if h.hexdigest() != expected:
            raise ValueError(f"Контрольна сума SHA-256 не збігається для '{file_path}'.")
        _log("Контрольна сума SHA-256 підтверджена.")

    with gzip.open(file_path, "rb") as gz:
        return gz.read()


def restore_db(file_path: Path, assume_yes: bool = False) -> None:
    sql_bytes = _verify_backup_file(file_path)

    if not assume_yes:
        ans = input(f"Дані в базі буде ЗАМІНЕНО вмістом '{file_path}'. Продовжити? [y/N] ")
        if ans.strip().lower() != "y":
            raise RuntimeError("Скасовано.")

    _log(f"Відновлюю з {file_path} ...")
    proc = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "db",
            "sh",
            "-c",
            'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
        ],
        input=sql_bytes,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"psql завершився з помилкою: {err}")
    _log("Готово.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Відновлення PostgreSQL з бекапу")
    parser.add_argument("-y", "--yes", action="store_true", help="Не питати підтвердження")
    parser.add_argument("file", help="Шлях до файлу .sql.gz")
    args = parser.parse_args(argv)
    try:
        restore_db(Path(args.file), assume_yes=args.yes)
    except Exception as exc:  # noqa: BLE001
        _log(f"ПОМИЛКА: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
