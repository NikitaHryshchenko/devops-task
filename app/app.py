import os
import time
from contextlib import contextmanager

import psycopg2
from flask import Flask, jsonify, request

app = Flask(__name__)

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://app:change_me@db:5432/appdb"
)


def get_conn():
    return psycopg2.connect(DATABASE_URL, connect_timeout=3)


@contextmanager
def db():
    """Курсор з автоматичним commit/rollback та закриттям з'єднання."""
    conn = get_conn()
    try:
        with conn:  # commit або rollback
            with conn.cursor() as cur:
                yield cur
    finally:
        conn.close()


def init_db(retries: int = 15, delay: int = 2) -> None:
    """Створює таблицю; чекає, поки БД стане доступною."""
    for attempt in range(1, retries + 1):
        try:
            with db() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS visits (
                        id         SERIAL PRIMARY KEY,
                        visited_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        user_agent TEXT
                    )
                    """
                )
            print("Database is ready", flush=True)
            return
        except psycopg2.OperationalError as exc:
            print(f"DB not ready ({attempt}/{retries}): {exc}", flush=True)
            time.sleep(delay)
    raise RuntimeError("Could not connect to the database")


@app.get("/")
def index():
    with db() as cur:
        cur.execute(
            "INSERT INTO visits (user_agent) VALUES (%s)",
            (request.headers.get("User-Agent", "unknown"),),
        )
        cur.execute("SELECT count(*) FROM visits")
        total = cur.fetchone()[0]
    return jsonify(message="Hello from Flask + PostgreSQL in Docker!", visits=total)


@app.get("/health")
def health():
    try:
        with db() as cur:
            cur.execute("SELECT 1")
        return jsonify(status="ok")
    except Exception as exc:  # noqa: BLE001
        return jsonify(status="error", detail=str(exc)), 503


# Викликається один раз: gunicorn запускається з --preload
init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
