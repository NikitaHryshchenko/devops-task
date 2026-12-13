"""Кросплатформний таск-раннер (заміна Makefile для Windows/Linux/macOS без make)."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(cmd: list[str], *, input_bytes: bytes | None = None) -> int:
    print("+", " ".join(cmd), flush=True)
    res = subprocess.run(cmd, cwd=ROOT, input=input_bytes, check=False)
    return res.returncode


def _http_get(url: str) -> tuple[int, str]:
    import ssl

    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(url, timeout=5, context=ctx) as resp:
        return resp.status, resp.read().decode("utf-8", errors="replace")


def cmd_help() -> int:
    print(
        "Кросплатформні команди (python scripts/task.py <команда>):\n"
        "  build          - зібрати образ додатку\n"
        "  up             - запустити основний стек (web + db + nginx + autoheal)\n"
        "  monitoring     - запустити стек + Prometheus, Alertmanager, Grafana, Loki, Promtail\n"
        "  down           - зупинити всі контейнери (дані БД зберігаються)\n"
        "  restart        - перезапустити стек\n"
        "  ps             - статуси контейнерів\n"
        "  logs [service] - логи сервісів (або одного сервісу)\n"
        "  shell [svc]    - shell у контейнері (за замовч. web)\n"
        "  smoke          - швидка перевірка запущеного стеку (HTTP/HTTPS)\n"
        "  test           - ruff + pytest у Docker-образі (--target test)\n"
        "  lint           - shellcheck, hadolint, promtool, amtool, compose config\n"
        "  backup         - бекап БД у ./backups\n"
        "  restore <file> - відновити БД з бекапу\n"
        "  verify-backup  - перевірити відновлення бекапу в ізольованому контейнері\n"
        "  archive-logs   - заархівувати старі .log файли\n"
        "  init-secrets   - згенерувати файли Docker Secrets у ./secrets/\n"
        "  migrate-up     - застосувати міграції Alembic вперед\n"
        "  migrate-down   - відкотити останню міграцію Alembic (-1)\n"
        "  clean          - зупинити й видалити контейнери, volumes і локальний образ"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Кросплатформний раннер задач проєкту")
    parser.add_argument("command", nargs="?", default="help")
    parser.add_argument("args", nargs=argparse.REMAINDER)
    ns = parser.parse_args(argv)
    cmd = ns.command
    extra = ns.args

    if cmd == "help":
        return cmd_help()
    if cmd == "build":
        return _run(["docker", "compose", "build", *extra])
    if cmd == "up":
        return _run(["docker", "compose", "up", "-d", "--build", "--wait", *extra])
    if cmd == "monitoring":
        return _run(
            ["docker", "compose", "--profile", "monitoring", "up", "-d", "--build", "--wait"]
        )
    if cmd == "down":
        return _run(["docker", "compose", "--profile", "monitoring", "down", *extra])
    if cmd == "restart":
        rc = _run(["docker", "compose", "--profile", "monitoring", "down"])
        return rc or _run(["docker", "compose", "up", "-d", "--build", "--wait"])
    if cmd == "ps":
        return _run(["docker", "compose", "--profile", "monitoring", "ps", *extra])
    if cmd == "logs":
        return _run(
            ["docker", "compose", "--profile", "monitoring", "logs", "-f", "--tail=100", *extra]
        )
    if cmd == "shell":
        svc = extra[0] if extra else "web"
        return _run(["docker", "compose", "exec", svc, "sh"])
    if cmd == "smoke":
        for url in (
            "http://localhost:8080/health",
            "http://localhost:8080/",
            "https://localhost:8443/health",
        ):
            code, body = _http_get(url)
            print(f"{url} -> {code}: {body.strip()}")
        return 0
    if cmd == "test":
        return _run(["docker", "build", "--target", "test", "--progress=plain", "."])
    if cmd == "lint":
        cwd_mount = os.fspath(ROOT)
        steps = [
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{cwd_mount}:/mnt",
                "-w",
                "/mnt",
                "koalaman/shellcheck:v0.10.0",
                "scripts/archive_logs.sh",
                "scripts/backup_db.sh",
                "scripts/restore_db.sh",
                "scripts/verify_backup.sh",
                "scripts/init_secrets.sh",
                "scripts/issue_cert.sh",
                "scripts/autoheal.sh",
                "nginx/10-self-signed-cert.sh",
                "nginx/20-letsencrypt-sync.sh",
                "monitoring/alertmanager/entrypoint.sh",
            ],
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{cwd_mount}/monitoring/prometheus:/etc/prometheus:ro",
                "--entrypoint",
                "promtool",
                "prom/prometheus:v3.1.0",
                "check",
                "config",
                "/etc/prometheus/prometheus.yml",
            ],
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{cwd_mount}/monitoring/prometheus:/etc/prometheus:ro",
                "--entrypoint",
                "promtool",
                "prom/prometheus:v3.1.0",
                "test",
                "rules",
                "/etc/prometheus/alerts_test.yml",
            ],
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{cwd_mount}/monitoring/alertmanager:/cfg:ro",
                "--entrypoint",
                "amtool",
                "prom/alertmanager:v0.28.0",
                "check-config",
                "/cfg/alertmanager.yml",
            ],
            ["docker", "compose", "--profile", "monitoring", "config", "--quiet"],
        ]
        for step in steps:
            rc = _run(step)
            if rc != 0:
                return rc
        dockerfile_bytes = (ROOT / "Dockerfile").read_bytes()
        return _run(
            ["docker", "run", "--rm", "-i", "hadolint/hadolint:v2.12.0"],
            input_bytes=dockerfile_bytes,
        )
    if cmd == "backup":
        return _run([sys.executable, "scripts/backup_db.py", *extra])
    if cmd == "restore":
        return _run([sys.executable, "scripts/restore_db.py", *extra])
    if cmd == "verify-backup":
        return _run([sys.executable, "scripts/verify_backup.py", *extra])
    if cmd == "archive-logs":
        return _run([sys.executable, "scripts/archive_logs.py", *extra])
    if cmd == "init-secrets":
        return _run([sys.executable, "scripts/init_secrets.py", *extra])
    if cmd == "migrate-up":
        return _run(
            ["docker", "compose", "exec", "-T", "web", "python", "migrate.py", "upgrade", *extra]
        )
    if cmd == "migrate-down":
        return _run(
            ["docker", "compose", "exec", "-T", "web", "python", "migrate.py", "downgrade", *extra]
        )
    if cmd == "clean":
        rc = _run(
            ["docker", "compose", "--profile", "monitoring", "down", "-v", "--remove-orphans"]
        )
        _run(["docker", "image", "rm", "devops-task-web:local"])
        return rc

    print(f"Невідома команда: {cmd}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
