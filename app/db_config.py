"""Конфігурація підключення до PostgreSQL з підтримкою Docker secrets та спецсимволів у паролях."""
import os
from pathlib import Path
from typing import Any

from sqlalchemy.engine import URL, make_url

DEFAULT_DATABASE_URL = "postgresql://app:change_me@db:5432/appdb"


def read_secret(env_var: str, file_env_var: str, default: str | None = None) -> str | None:
    """Читає значення з файлу (*_FILE, наприклад Docker secret) або змінної оточення."""
    file_path = os.environ.get(file_env_var)
    if file_path:
        path = Path(file_path)
        if path.is_file():
            return path.read_text(encoding="utf-8").rstrip("\r\n")
        raise FileNotFoundError(f"Файл секрету {file_env_var}={file_path!r} не знайдено")
    return os.environ.get(env_var, default)


def get_connect_kwargs() -> dict[str, Any]:
    """Повертає параметри для psycopg2.connect().

    Якщо задано POSTGRES_HOST або POSTGRES_PASSWORD(_FILE), передає параметри
    окремими аргументами — це дозволяє безпечно використовувати будь-які
    спецсимволи у паролі без ручного URL-кодування.
    """
    database_url = read_secret("DATABASE_URL", "DATABASE_URL_FILE")
    if database_url:
        return {"dsn": database_url, "connect_timeout": 3}

    has_discrete = any(
        os.environ.get(name)
        for name in (
            "POSTGRES_HOST",
            "POSTGRES_PORT",
            "POSTGRES_USER",
            "POSTGRES_PASSWORD",
            "POSTGRES_PASSWORD_FILE",
            "POSTGRES_DB",
        )
    )
    if has_discrete:
        return {
            "host": os.environ.get("POSTGRES_HOST", "db"),
            "port": int(os.environ.get("POSTGRES_PORT", "5432")),
            "user": os.environ.get("POSTGRES_USER", "app"),
            "password": read_secret("POSTGRES_PASSWORD", "POSTGRES_PASSWORD_FILE", "change_me"),
            "dbname": os.environ.get("POSTGRES_DB", "appdb"),
            "connect_timeout": 3,
        }

    return {"dsn": DEFAULT_DATABASE_URL, "connect_timeout": 3}


def get_sqlalchemy_url() -> URL:
    """Повертає URL для SQLAlchemy / Alembic, коректно екрануючи спецсимволи."""
    database_url = read_secret("DATABASE_URL", "DATABASE_URL_FILE")
    if database_url:
        url = make_url(database_url)
        if url.drivername == "postgresql":
            return url.set(drivername="postgresql+psycopg2")
        return url

    kwargs = get_connect_kwargs()
    if "dsn" in kwargs:
        url = make_url(kwargs["dsn"])
        return url.set(drivername="postgresql+psycopg2") if url.drivername == "postgresql" else url

    return URL.create(
        drivername="postgresql+psycopg2",
        username=kwargs["user"],
        password=kwargs["password"],
        host=kwargs["host"],
        port=kwargs["port"],
        database=kwargs["dbname"],
    )
