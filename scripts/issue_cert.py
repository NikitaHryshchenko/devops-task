"""Кросплатформне отримання TLS-сертифіката Let's Encrypt через Certbot."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def main() -> int:
    _load_dotenv()
    domain = os.environ.get("TLS_DOMAIN", "localhost").strip()
    email = os.environ.get("CERTBOT_EMAIL", "").strip()
    if not domain or domain == "localhost":
        print("ПОМИЛКА: задайте публічний домен TLS_DOMAIN у .env (не localhost).", file=sys.stderr)
        return 1
    if not email:
        print("ПОМИЛКА: задайте CERTBOT_EMAIL у .env.", file=sys.stderr)
        return 1

    cmd = [
        "docker",
        "compose",
        "--profile",
        "letsencrypt",
        "run",
        "--rm",
        "--entrypoint",
        "certbot",
        "certbot",
        "certonly",
        "--webroot",
        "-w",
        "/var/www/certbot",
        "-d",
        domain,
        "--email",
        email,
        "--agree-tos",
        "--no-eff-email",
        "--non-interactive",
    ]
    if os.environ.get("CERTBOT_STAGING") == "1":
        cmd.append("--staging")

    subprocess.run(cmd, cwd=ROOT, check=True)
    subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "nginx",
            "sh",
            "-c",
            f'cp "/etc/letsencrypt/live/{domain}/fullchain.pem" /etc/nginx/certs/tls.crt && '
            f'cp "/etc/letsencrypt/live/{domain}/privkey.pem" /etc/nginx/certs/tls.key && '
            "chmod 600 /etc/nginx/certs/tls.key && nginx -s reload",
        ],
        cwd=ROOT,
        check=True,
    )
    print(f"Готово: сертифікат Let's Encrypt для {domain} активовано.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
