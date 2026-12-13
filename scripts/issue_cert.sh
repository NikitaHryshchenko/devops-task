#!/usr/bin/env bash
# issue_cert.sh — отримує TLS-сертифікат Let's Encrypt через Certbot (HTTP-01)
# та застосовує його в Nginx без простою.
#
# Потрібно у .env або змінних оточення:
#   TLS_DOMAIN=example.com
#   CERTBOT_EMAIL=admin@example.com
set -euo pipefail

if [[ -f .env ]]; then
    set -a
    # shellcheck disable=SC1091
    . ./.env
    set +a
fi

TLS_DOMAIN="${TLS_DOMAIN:-localhost}"
CERTBOT_EMAIL="${CERTBOT_EMAIL:-}"
STAGING_FLAG=()
if [[ "${CERTBOT_STAGING:-0}" == "1" ]]; then
    STAGING_FLAG+=(--staging)
fi

if [[ "$TLS_DOMAIN" == "localhost" || -z "$TLS_DOMAIN" ]]; then
    echo "ПОМИЛКА: задайте публічний домен TLS_DOMAIN у .env (не localhost)." >&2
    exit 1
fi
if [[ -z "$CERTBOT_EMAIL" ]]; then
    echo "ПОМИЛКА: задайте CERTBOT_EMAIL у .env для реєстрації в Let's Encrypt." >&2
    exit 1
fi

echo "Отримання сертифіката Let's Encrypt для ${TLS_DOMAIN}..."
docker compose --profile letsencrypt run --rm --entrypoint certbot certbot \
    certonly --webroot -w /var/www/certbot \
    -d "$TLS_DOMAIN" \
    --email "$CERTBOT_EMAIL" \
    --agree-tos --no-eff-email --non-interactive \
    "${STAGING_FLAG[@]}"

echo "Оновлення сертифікатів у контейнері nginx..."
docker compose exec -T nginx sh -c '
    cp "/etc/letsencrypt/live/'"$TLS_DOMAIN"'/fullchain.pem" /etc/nginx/certs/tls.crt &&
    cp "/etc/letsencrypt/live/'"$TLS_DOMAIN"'/privkey.pem" /etc/nginx/certs/tls.key &&
    chmod 600 /etc/nginx/certs/tls.key &&
    nginx -s reload
'
echo "Готово: Let's Encrypt сертифікат для ${TLS_DOMAIN} активовано."
