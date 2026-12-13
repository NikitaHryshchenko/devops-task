"""Тести раннера міграцій Alembic (upgrade, downgrade, legacy-сумісність і advisory lock)."""
import sqlite3
from contextlib import contextmanager

import sqlalchemy as sa

import db_config
import migrate


def _sqlite_sa_engine(db_path):
    return sa.create_engine(f"sqlite:///{db_path}")


def test_alembic_upgrade_and_downgrade_cycle(tmp_path, monkeypatch):
    """Перевіряє застосування міграцій вперед і повний відкат назад."""

    @contextmanager
    def noop_lock(_conn):
        yield

    monkeypatch.setattr(migrate, "_advisory_lock", noop_lock)

    engine = _sqlite_sa_engine(tmp_path / "test.db")
    with engine.connect() as conn:
        applied = migrate.apply_migrations(conn)
        assert applied == ["001", "002"]
        assert migrate.get_current_revisions(conn) == ("002",)
        assert sa.inspect(conn).has_table("visits")

        # Повторний запуск ідемпотентний
        assert migrate.apply_migrations(conn) == []

        # Відкат на 1 крок (002 -> 001)
        reverted = migrate.rollback_migrations(conn, "-1")
        assert reverted == ["002"]
        assert migrate.get_current_revisions(conn) == ("001",)
        assert sa.inspect(conn).has_table("visits")

        # Повний відкат (001 -> base)
        reverted_all = migrate.rollback_migrations(conn, "base")
        assert reverted_all == ["001"]
        assert migrate.get_current_revisions(conn) == ()
        assert not sa.inspect(conn).has_table("visits")
    engine.dispose()


def test_legacy_schema_migrations_are_stamped(tmp_path, monkeypatch):
    """База зі старою таблицею schema_migrations плавно переходить на Alembic."""

    @contextmanager
    def noop_lock(_conn):
        yield

    monkeypatch.setattr(migrate, "_advisory_lock", noop_lock)

    db_file = tmp_path / "legacy.db"
    raw = sqlite3.connect(db_file)
    raw.execute("CREATE TABLE schema_migrations (version TEXT PRIMARY KEY)")
    raw.execute("INSERT INTO schema_migrations VALUES ('001_create_visits')")
    raw.execute("INSERT INTO schema_migrations VALUES ('002_visits_visited_at_index')")
    raw.execute(
        "CREATE TABLE visits (id INTEGER PRIMARY KEY, visited_at TEXT, user_agent TEXT)"
    )
    raw.commit()
    raw.close()

    engine = _sqlite_sa_engine(db_file)
    with engine.connect() as conn:
        applied = migrate.apply_migrations(conn)
        assert applied == []
        assert migrate.get_current_revisions(conn) == ("002",)
    engine.dispose()


def test_advisory_lock_is_released_on_error(monkeypatch):
    """Навіть при помилці міграції pg_advisory_unlock викликається обов'язково."""

    class FakeCursor:
        def __init__(self):
            self.executed = []

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql, params=None):
            self.executed.append((sql.strip(), params))

    class FakeConn:
        def __init__(self):
            self.cur = FakeCursor()
            self.commits = 0
            self.rollbacks = 0

        def cursor(self):
            return self.cur

        def commit(self):
            self.commits += 1

        def rollback(self):
            self.rollbacks += 1

    class FakeSAConn:
        def __init__(self):
            self.rollbacks = 0

        def commit(self):
            pass

        def rollback(self):
            self.rollbacks += 1

    fake_sa_conn = FakeSAConn()

    @contextmanager
    def fake_sa(_conn):
        yield fake_sa_conn

    def failing_upgrade(_cfg, _target):
        raise RuntimeError("boom")

    conn = FakeConn()
    monkeypatch.setattr(migrate, "_borrowed_sa_connection", fake_sa)
    monkeypatch.setattr(migrate, "_sync_legacy_schema_migrations", lambda *_a: None)
    monkeypatch.setattr(migrate, "_current_heads", lambda *_a: ())
    monkeypatch.setattr(migrate.command, "upgrade", failing_upgrade)

    try:
        migrate.apply_migrations(conn)
    except RuntimeError:
        pass
    else:
        raise AssertionError("очікували виняток")

    assert fake_sa_conn.rollbacks == 1
    assert any("pg_advisory_unlock" in sql for sql, _ in conn.cur.executed)


def test_db_config_supports_special_chars_and_secret_files(tmp_path, monkeypatch):
    """Паролі зі спецсимволами та файли секретів (*_FILE) обробляються коректно."""
    secret_file = tmp_path / "pg_pass.txt"
    secret_file.write_text("p@ss:w/ord#123!%&\n", encoding="utf-8")

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL_FILE", raising=False)
    monkeypatch.setenv("POSTGRES_HOST", "db")
    monkeypatch.setenv("POSTGRES_USER", "app")
    monkeypatch.setenv("POSTGRES_PASSWORD_FILE", str(secret_file))
    monkeypatch.setenv("POSTGRES_DB", "appdb")

    kwargs = db_config.get_connect_kwargs()
    assert kwargs["password"] == "p@ss:w/ord#123!%&"
    assert kwargs["host"] == "db"

    sa_url = db_config.get_sqlalchemy_url()
    assert sa_url.password == "p@ss:w/ord#123!%&"
    assert sa_url.username == "app"
