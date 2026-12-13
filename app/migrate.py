"""Управління міграціями БД на базі Alembic із підтримкою відкату та advisory lock."""
import argparse
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from db_config import get_connect_kwargs

ALEMBIC_INI = Path(__file__).parent / "alembic.ini"
ALEMBIC_DIR = Path(__file__).parent / "alembic"
MIGRATIONS_DIR = ALEMBIC_DIR / "versions"
LOCK_ID = 727_274  # довільний ідентифікатор PostgreSQL advisory lock

# Мапінг старих SQL-файлів (до переходу на Alembic) на ревізії Alembic
_LEGACY_REVISION_MAP = (
    ("002_visits_visited_at_index", "002"),
    ("001_create_visits", "001"),
)


def _make_config(sa_conn: sa.Connection | None = None) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_DIR))
    cfg.attributes["skip_logging_config"] = True
    if sa_conn is not None:
        cfg.attributes["connection"] = sa_conn
    return cfg


@contextmanager
def _borrowed_sa_connection(conn) -> Iterator[sa.Connection]:
    if isinstance(conn, sa.Connection):
        yield conn
        return
    # StaticPool повторно використовує вже відкрите з'єднання без виклику conn.close()
    engine = sa.create_engine(
        "postgresql+psycopg2://",
        creator=lambda: conn,
        poolclass=sa.pool.StaticPool,
    )
    with engine.connect() as sa_conn:
        yield sa_conn


@contextmanager
def _advisory_lock(conn) -> Iterator[None]:
    """Захищає від одночасного запуску міграцій кількома репліками/воркерами."""
    with conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
        conn.commit()
    try:
        yield
    finally:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
                conn.commit()
        except Exception:  # noqa: BLE001
            conn.rollback()


def _sync_legacy_schema_migrations(sa_conn: sa.Connection, cfg: Config) -> None:
    """Якщо БД раніше мігрувалась через schema_migrations, позначає ревізію в Alembic."""
    inspector = sa.inspect(sa_conn)
    if inspector.has_table("alembic_version") or not inspector.has_table("schema_migrations"):
        return

    rows = sa_conn.execute(sa.text("SELECT version FROM schema_migrations")).fetchall()
    done = {row[0] for row in rows}
    for legacy_name, rev in _LEGACY_REVISION_MAP:
        if legacy_name in done:
            command.stamp(cfg, rev)
            sa_conn.commit()
            return


def _current_heads(sa_conn: sa.Connection) -> tuple[str, ...]:
    ctx = MigrationContext.configure(sa_conn)
    return ctx.get_current_heads()


def _revisions_between(
    cfg: Config,
    start: tuple[str, ...],
    end: tuple[str, ...],
    *,
    is_downgrade: bool = False,
) -> list[str]:
    if start == end:
        return []
    script = ScriptDirectory.from_config(cfg)
    if is_downgrade:
        upper = start[0]
        lower = end[0] if end else "base"
        return [r.revision for r in script.iterate_revisions(upper, lower)]
    lower = start[0] if start else "base"
    upper = end[0] if end else "head"
    revs = [r.revision for r in script.iterate_revisions(upper, lower)]
    return list(reversed(revs))


def apply_migrations(conn, target: str = "head") -> list[str]:
    """Застосовує міграції вперед до target (за замовчуванням head)."""
    with _advisory_lock(conn):
        with _borrowed_sa_connection(conn) as sa_conn:
            cfg = _make_config(sa_conn)
            _sync_legacy_schema_migrations(sa_conn, cfg)
            before = _current_heads(sa_conn)
            try:
                command.upgrade(cfg, target)
                sa_conn.commit()
            except Exception:
                sa_conn.rollback()
                raise
            after = _current_heads(sa_conn)
            return _revisions_between(cfg, before, after, is_downgrade=False)


def rollback_migrations(conn, target: str = "-1") -> list[str]:
    """Відкочує міграції назад до target (за замовчуванням на 1 ревізію: '-1')."""
    with _advisory_lock(conn):
        with _borrowed_sa_connection(conn) as sa_conn:
            cfg = _make_config(sa_conn)
            before = _current_heads(sa_conn)
            if not before:
                return []
            try:
                command.downgrade(cfg, target)
                sa_conn.commit()
            except Exception:
                sa_conn.rollback()
                raise
            after = _current_heads(sa_conn)
            return _revisions_between(cfg, before, after, is_downgrade=True)


def get_current_revisions(conn) -> tuple[str, ...]:
    """Повертає поточні ревізії Alembic у БД."""
    with _borrowed_sa_connection(conn) as sa_conn:
        return _current_heads(sa_conn)


def main() -> None:
    import psycopg2

    parser = argparse.ArgumentParser(description="Керування міграціями БД (Alembic)")
    sub = parser.add_subparsers(dest="action", required=True)

    up_p = sub.add_parser("upgrade", help="Застосувати міграції вперед")
    up_p.add_argument("revision", nargs="?", default="head")

    down_p = sub.add_parser("downgrade", help="Відкотити міграції назад")
    down_p.add_argument("revision", nargs="?", default="-1")

    sub.add_parser("current", help="Показати поточну ревізію БД")

    args = parser.parse_args()
    conn = psycopg2.connect(**get_connect_kwargs())
    try:
        if args.action == "upgrade":
            applied = apply_migrations(conn, args.revision)
            print(f"Applied: {', '.join(applied) if applied else 'nothing to do'}")
        elif args.action == "downgrade":
            reverted = rollback_migrations(conn, args.revision)
            print(f"Reverted: {', '.join(reverted) if reverted else 'nothing to do'}")
        elif args.action == "current":
            revs = get_current_revisions(conn)
            print(f"Current: {', '.join(revs) if revs else 'base (empty)'}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
