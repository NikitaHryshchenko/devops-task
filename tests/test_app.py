"""Unit-тести Flask-додатку: БД підміняється фейковою, Postgres не потрібен."""
from contextlib import contextmanager

import pytest

import app as app_module


class FakeCursor:
    def __init__(self):
        self.queries = []
        self.visits = 41

    def execute(self, sql, params=None):
        self.queries.append(sql)
        if sql.lstrip().upper().startswith("INSERT"):
            self.visits += 1

    def fetchone(self):
        return (self.visits,)


@pytest.fixture
def cursor(monkeypatch):
    cur = FakeCursor()

    @contextmanager
    def fake_db():
        yield cur

    monkeypatch.setattr(app_module, "db", fake_db)
    return cur


@pytest.fixture
def client():
    app_module.app.testing = True
    return app_module.app.test_client()


def test_index_counts_visits(client, cursor):
    resp = client.get("/", headers={"User-Agent": "pytest"})
    assert resp.status_code == 200
    assert resp.get_json()["visits"] == 42
    assert any("INSERT INTO visits" in q for q in cursor.queries)


def test_health_ok(client, cursor):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}


def test_health_returns_503_when_db_is_down(client, monkeypatch):
    @contextmanager
    def broken_db():
        raise RuntimeError("db is down")
        yield  # pragma: no cover

    monkeypatch.setattr(app_module, "db", broken_db)
    resp = client.get("/health")
    assert resp.status_code == 503
    body = resp.get_json()
    assert body["status"] == "error"
    assert "db is down" in body["detail"]


def test_metrics_exposes_request_counters(client, cursor):
    client.get("/health")
    text = client.get("/metrics").get_data(as_text=True)
    assert "http_requests_total" in text
    assert 'endpoint="/health"' in text
    assert "http_request_duration_seconds_bucket" in text


def test_unknown_paths_do_not_create_label_per_url(client):
    client.get("/some/random/path-1")
    client.get("/some/random/path-2")
    text = client.get("/metrics").get_data(as_text=True)
    assert 'endpoint="unmatched"' in text
    assert "path-1" not in text


def test_metrics_endpoint_is_not_counted(client):
    client.get("/metrics")
    text = client.get("/metrics").get_data(as_text=True)
    assert 'endpoint="/metrics"' not in text
