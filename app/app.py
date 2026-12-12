import os
import time
from contextlib import contextmanager

import psycopg2
from flask import Flask, Response, g, jsonify, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
    multiprocess,
)

from migrate import apply_migrations

app = Flask(__name__)

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://app:change_me@db:5432/appdb"
)

# --- Метрики Prometheus ------------------------------------------------------
# Усі метрики з labels: значення створюються лише під час запитів (вже у
# воркерах gunicorn), тому multiprocess-режим працює коректно з --preload.
REQUESTS = Counter(
    "http_requests_total",
    "Кількість HTTP-запитів",
    ["method", "endpoint", "status"],
)
LATENCY = Histogram(
    "http_request_duration_seconds",
    "Тривалість обробки HTTP-запиту",
    ["method", "endpoint"],
)


@app.before_request
def _start_timer():
    g.start_time = time.perf_counter()


@app.after_request
def _record_metrics(response):
    if request.path != "/metrics":
        # url_rule замість path — щоб не роздувати кількість серій на 404
        endpoint = request.url_rule.rule if request.url_rule else "unmatched"
        LATENCY.labels(request.method, endpoint).observe(
            time.perf_counter() - g.get("start_time", time.perf_counter())
        )
        REQUESTS.labels(request.method, endpoint, str(response.status_code)).inc()
    return response


# --- База даних --------------------------------------------------------------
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
    """Застосовує міграції; чекає, поки БД стане доступною."""
    for attempt in range(1, retries + 1):
        try:
            conn = get_conn()
            try:
                applied = apply_migrations(conn)
            finally:
                conn.close()
            if applied:
                print(f"Applied migrations: {', '.join(applied)}", flush=True)
            print("Database is ready", flush=True)
            return
        except psycopg2.OperationalError as exc:
            print(f"DB not ready ({attempt}/{retries}): {exc}", flush=True)
            time.sleep(delay)
    raise RuntimeError("Could not connect to the database")


# --- Маршрути ----------------------------------------------------------------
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


@app.get("/metrics")
def metrics():
    """Метрики для Prometheus (через Nginx назовні не віддаються)."""
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        # gunicorn має кілька воркерів — збираємо метрики з усіх процесів
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
    else:
        registry = REGISTRY
    return Response(generate_latest(registry), mimetype=CONTENT_TYPE_LATEST)


# Викликається один раз у master-процесі (gunicorn з preload_app = True).
# У unit-тестах (SKIP_DB_INIT=1) бази немає, тому міграції пропускаються.
if os.environ.get("SKIP_DB_INIT") != "1":
    init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
