"""Інтеграційні тести з реальним PostgreSQL.

Запускаються лише коли задано TEST_DATABASE_URL (у CI — service container).
"""
import os

import psycopg2
import pytest

import migrate

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL не задано")


@pytest.fixture
def conn():
    connection = psycopg2.connect(URL)
    with connection.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS visits, schema_migrations, alembic_version CASCADE")
    connection.commit()
    yield connection
    connection.close()


def test_migrations_create_schema_and_support_rollback(conn):
    first = migrate.apply_migrations(conn)
    assert first == ["001", "002"], "на чистій базі мають застосуватись міграції"
    assert migrate.apply_migrations(conn) == []

    with conn.cursor() as cur:
        cur.execute("INSERT INTO visits (user_agent) VALUES ('test')")
        cur.execute("SELECT count(*) FROM visits")
        assert cur.fetchone()[0] == 1
        cur.execute("SELECT version_num FROM alembic_version")
        assert cur.fetchone()[0] == "002"
    conn.commit()

    # Перевірка реального відкату індексу й таблиці в PostgreSQL
    assert migrate.rollback_migrations(conn, "-1") == ["002"]
    assert migrate.get_current_revisions(conn) == ("001",)
    assert migrate.rollback_migrations(conn, "base") == ["001"]
    assert migrate.get_current_revisions(conn) == ()


def test_migrations_work_on_pre_existing_table(conn):
    """База, створена до появи міграцій, не ламається."""
    with conn.cursor() as cur:
        cur.execute(
            "CREATE TABLE visits (id SERIAL PRIMARY KEY, visited_at TIMESTAMPTZ "
            "NOT NULL DEFAULT now(), user_agent TEXT)"
        )
    conn.commit()
    assert migrate.apply_migrations(conn) == ["001", "002"]
