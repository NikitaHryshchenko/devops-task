#!/usr/bin/env bash
# init_secrets.sh — генерує локальні файли секретів для Docker Secrets (./secrets/*.txt).
# Використовує випадкові символи, включаючи спецсимволи. Не перезаписує існуючі файли без -f.
set -euo pipefail

FORCE=0
if [[ "${1:-}" == "-f" || "${1:-}" == "--force" ]]; then
    FORCE=1
fi

SECRETS_DIR="${SECRETS_DIR:-./secrets}"
mkdir -p "$SECRETS_DIR"
chmod 700 "$SECRETS_DIR"

generate_secret() {
    local file="$1"
    if [[ -s "$file" && "$FORCE" -ne 1 ]]; then
        echo "Секрет вже існує (пропуск): $file"
        return
    fi
    # Генеруємо пароль із літер, цифр та безпечних спецсимволів ('-' у кінці, щоб tr не сприймав як діапазон).
    # Читаємо скінченні порції, щоб уникнути SIGPIPE/EPIPE у середовищах на кшталт GitHub Actions.
    local pw=""
    while [[ ${#pw} -lt 32 ]]; do
        pw+="$(head -c 256 /dev/urandom | LC_ALL=C tr -dc 'A-Za-z0-9!@#%^&*_+=-')"
    done
    printf '%s' "${pw:0:32}" > "$file"
    # 0644 потрібні, щоб non-root контейнери (web, postgres-exporter, grafana) могли читати
    # bind-mounted файл у /run/secrets/, тоді як сама директорія ./secrets лишається 0700
    chmod 644 "$file"
    echo "Створено секрет: $file"
}

generate_secret "$SECRETS_DIR/postgres_password.txt"
generate_secret "$SECRETS_DIR/grafana_admin_password.txt"
