#!/bin/sh
# Виконується офіційним entrypoint-ом образу nginx перед стартом (docker-entrypoint.d).
# Створює самопідписаний сертифікат, якщо його ще немає. Сертифікат зберігається
# у volume `certs`, тому генерується один раз.
#
# Для продакшену замініть tls.crt/tls.key на справжній сертифікат (Let's Encrypt).
#
# Увага: без `exit` — якщо файл не виконуваний (Windows), entrypoint його "source"-ить.

CERT_DIR="${CERT_DIR:-/etc/nginx/certs}"

if [ -s "$CERT_DIR/tls.crt" ] && [ -s "$CERT_DIR/tls.key" ]; then
    echo "10-self-signed-cert: сертифікат уже є, пропускаю"
else
    command -v openssl >/dev/null 2>&1 || apk add --no-cache openssl >/dev/null
    mkdir -p "$CERT_DIR"
    openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
        -keyout "$CERT_DIR/tls.key" -out "$CERT_DIR/tls.crt" \
        -subj "/CN=localhost" \
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
    chmod 600 "$CERT_DIR/tls.key"
    echo "10-self-signed-cert: створено самопідписаний сертифікат у $CERT_DIR"
fi
