"""Генератор файлів Docker Secrets (кросплатформно: Windows, Linux, macOS)."""
from __future__ import annotations

import argparse
import os
import secrets
import string
from pathlib import Path

ALPHABET = string.ascii_letters + string.digits + "!@#%^&*_-+="


def generate_secret(path: Path, force: bool = False) -> bool:
    """Створює файл секрету з випадковим паролем. Повертає True, якщо файл створено."""
    if path.is_file() and path.stat().st_size > 0 and not force:
        print(f"Секрет вже існує (пропуск): {path}")
        return False
    password = "".join(secrets.choice(ALPHABET) for _ in range(32))
    path.write_text(password, encoding="utf-8")
    if os.name != "nt":
        os.chmod(path, 0o600)
    print(f"Створено секрет: {path}")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Генерація файлів Docker Secrets")
    parser.add_argument("-f", "--force", action="store_true", help="Перезаписати існуючі секрети")
    parser.add_argument(
        "--dir", default="secrets", help="Директорія для секретів (за замовч. secrets)"
    )
    args = parser.parse_args()

    secrets_dir = Path(args.dir)
    secrets_dir.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(secrets_dir, 0o700)

    generate_secret(secrets_dir / "postgres_password.txt", force=args.force)
    generate_secret(secrets_dir / "grafana_admin_password.txt", force=args.force)


if __name__ == "__main__":
    main()
