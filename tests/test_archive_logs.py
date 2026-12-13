"""Unit-тести кросплатформного скрипту архівування логів scripts/archive_logs.py."""
import os
import sys
import tarfile
import time
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if not (SCRIPTS_DIR / "archive_logs.py").is_file():
    pytest.skip(
        "scripts/ виключено з .dockerignore всередині Docker test stage",
        allow_module_level=True,
    )

sys.path.insert(0, str(SCRIPTS_DIR))

import archive_logs  # noqa: E402


def test_archive_logs_dry_run_and_archive(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    old1 = tmp_path / "old.log"
    old2 = sub / "old file.log"
    new = tmp_path / "new.log"

    old1.write_text("old1", encoding="utf-8")
    old2.write_text("old2", encoding="utf-8")
    new.write_text("new", encoding="utf-8")

    old_ts = time.time() - (10 * 24 * 60 * 60)
    os.utime(old1, (old_ts, old_ts))
    os.utime(old2, (old_ts, old_ts))

    # Сухий запуск не створює архів і не видаляє файли
    assert archive_logs.archive_logs(tmp_path, days=7, dry_run=True) == 0
    assert old1.exists() and old2.exists()
    assert not list(tmp_path.glob("logs_*.tar.gz"))

    # Звичайний запуск архівує лише старі файли та видаляє оригінали
    assert archive_logs.archive_logs(tmp_path, days=7, dry_run=False) == 0
    archives = list(tmp_path.glob("logs_*.tar.gz"))
    assert len(archives) == 1
    assert not old1.exists() and not old2.exists()
    assert new.exists()

    with tarfile.open(archives[0], "r:gz") as tar:
        names = sorted(tar.getnames())
    assert names == ["old.log", "sub/old file.log"]


def test_archive_logs_nonexistent_dir(tmp_path):
    assert archive_logs.archive_logs(tmp_path / "missing") == 2
