"""Кросплатформне архівування старих .log файлів (Windows, Linux, macOS)."""
from __future__ import annotations

import argparse
import os
import sys
import tarfile
import time
from datetime import datetime
from pathlib import Path


def _log(level: str, msg: str, stream=None) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [{level:<5}] {msg}", file=stream or sys.stdout)


def find_old_logs(target_dir: Path, days: int, now: float | None = None) -> list[Path]:
    """Повертає відсортовані відносні шляхи *.log, старших за days * 24 год."""
    cutoff = (now if now is not None else time.time()) - (days * 24 * 60 * 60)
    results: list[Path] = []
    for path in sorted(target_dir.rglob("*.log")):
        if path.is_file() and path.stat().st_mtime < cutoff:
            results.append(path.relative_to(target_dir))
    return results


def archive_logs(target_dir: Path, days: int = 7, dry_run: bool = False) -> int:
    """Архівує старі .log файли та видаляє оригінали лише після перевірки архіву."""
    if not target_dir.is_dir():
        _log("ERROR", f"Директорія '{target_dir}' не існує.", sys.stderr)
        return 2
    if not os.access(target_dir, os.R_OK | os.W_OK):
        _log("ERROR", f"Немає прав на читання/запис у '{target_dir}'.", sys.stderr)
        return 3

    _log("INFO", f"Старт. Директорія: {target_dir}, поріг віку: {days} днів.")
    files = find_old_logs(target_dir, days)
    if not files:
        _log("INFO", f"Файлів .log старших за {days} днів не знайдено. Нічого робити.")
        return 0

    _log("INFO", f"Знайдено файлів: {len(files)}")
    for rel in files:
        size = (target_dir / rel).stat().st_size
        _log("INFO", f"  -> {rel.as_posix()} ({size} B)")

    if dry_run:
        _log("INFO", "Сухий запуск (-n): нічого не архівую і не видаляю.")
        return 0

    archive = target_dir / f"logs_{datetime.now().strftime('%Y-%m-%d')}.tar.gz"
    if archive.exists():
        archive = target_dir / f"logs_{datetime.now().strftime('%Y-%m-%d_%H%M%S')}.tar.gz"
        _log("WARN", f"Архів за сьогодні вже існує, нова назва: {archive.name}", sys.stderr)

    _log("INFO", f"Створюю архів: {archive}")
    try:
        with tarfile.open(archive, "w:gz") as tar:
            for rel in files:
                tar.add(target_dir / rel, arcname=rel.as_posix())
        with tarfile.open(archive, "r:gz") as tar:
            members = [m for m in tar.getmembers() if m.isfile()]
            if len(members) != len(files):
                raise RuntimeError(
                    f"У архіві {len(members)} файлів, очікувалось {len(files)}."
                )
    except Exception as exc:  # noqa: BLE001
        _log("ERROR", f"Помилка під час архівування ({exc}). Оригінали НЕ видалено.", sys.stderr)
        if archive.exists():
            archive.unlink()
        return 4

    _log("INFO", f"Архів перевірено: {archive.stat().st_size} B, файлів: {len(files)}")

    failed = 0
    deleted = 0
    for rel in files:
        try:
            (target_dir / rel).unlink()
            _log("INFO", f"Видалено: {rel.as_posix()}")
            deleted += 1
        except OSError as exc:
            _log("WARN", f"Не вдалося видалити {rel.as_posix()}: {exc}", sys.stderr)
            failed += 1

    _log("INFO", f"Готово. Заархівовано: {len(files)}, видалено: {deleted}, помилок: {failed}")
    return 0 if failed == 0 else 5


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Кросплатформне архівування .log файлів, старших за N днів."
    )
    parser.add_argument(
        "-d", "--days", type=int, default=7, help="Поріг віку у днях (за замовч. 7)"
    )
    parser.add_argument("-n", "--dry-run", action="store_true", help="Сухий запуск без змін")
    parser.add_argument("directory", help="Директорія з логами")
    args = parser.parse_args(argv)

    if args.days < 0:
        _log("ERROR", f"Значення --days має бути >= 0, отримано {args.days}.", sys.stderr)
        return 1

    return archive_logs(Path(args.directory), days=args.days, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
