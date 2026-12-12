"""Мінімалістичні SQL-міграції.

* файли `migrations/NNN_name.sql` застосовуються по одному, у порядку назв;
* застосовані версії записуються в таблицю `schema_migrations`;
* advisory lock не дає двом процесам (кільком репліках) мігрувати одночасно;
* кожна міграція виконується в окремій транзакції.

Для великих проєктів варто перейти на Alembic; тут цього достатньо.
"""
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
LOCK_ID = 727_274  # довільне число-ідентифікатор advisory lock


def apply_migrations(conn, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Застосовує нові міграції, повертає список застосованих версій."""
    applied: list[str] = []
    with conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
        try:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version    TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            conn.commit()

            cur.execute("SELECT version FROM schema_migrations")
            done = {row[0] for row in cur.fetchall()}

            for path in sorted(directory.glob("*.sql")):
                if path.stem in done:
                    continue
                cur.execute(path.read_text(encoding="utf-8"))
                cur.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)", (path.stem,)
                )
                conn.commit()
                applied.append(path.stem)
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
            conn.commit()
    return applied
