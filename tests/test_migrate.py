"""Тести раннера міграцій на фейковому з'єднанні."""
import migrate


class FakeCursor:
    def __init__(self, done):
        self.done = done
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql.strip(), params))

    def fetchall(self):
        return [(v,) for v in self.done]


class FakeConn:
    def __init__(self, done=()):
        self.cur = FakeCursor(done)
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def make_dir(tmp_path, names):
    for name in names:
        (tmp_path / f"{name}.sql").write_text(f"SELECT '{name}';", encoding="utf-8")
    return tmp_path


def test_applies_in_name_order(tmp_path):
    directory = make_dir(tmp_path, ["002_b", "001_a", "003_c"])
    conn = FakeConn()
    assert migrate.apply_migrations(conn, directory) == ["001_a", "002_b", "003_c"]


def test_skips_already_applied(tmp_path):
    directory = make_dir(tmp_path, ["001_a", "002_b"])
    conn = FakeConn(done=["001_a"])
    assert migrate.apply_migrations(conn, directory) == ["002_b"]


def test_nothing_to_do(tmp_path):
    directory = make_dir(tmp_path, ["001_a"])
    conn = FakeConn(done=["001_a"])
    assert migrate.apply_migrations(conn, directory) == []


def test_lock_is_released_even_on_error(tmp_path):
    directory = make_dir(tmp_path, ["001_a"])
    conn = FakeConn()

    original = conn.cur.execute

    def failing(sql, params=None):
        if sql.strip().startswith("SELECT '001_a'"):
            raise RuntimeError("boom")
        original(sql, params)

    conn.cur.execute = failing
    try:
        migrate.apply_migrations(conn, directory)
    except RuntimeError:
        pass
    else:
        raise AssertionError("очікували виняток")

    assert conn.rollbacks == 1
    assert any("pg_advisory_unlock" in sql for sql, _ in conn.cur.executed)


def test_real_migrations_are_well_formed():
    names = [p.stem for p in sorted(migrate.MIGRATIONS_DIR.glob("*.sql"))]
    assert names, "немає жодної міграції"
    assert names == sorted(names)
    assert all(n[:3].isdigit() for n in names)
