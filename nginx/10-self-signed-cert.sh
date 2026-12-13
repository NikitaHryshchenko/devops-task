#!/bin/sh
# Виконується офіційним entrypoint-ом образу nginx перед стартом (docker-entrypoint.d).
# 1) Якщо задано TLS_DOMAIN (!= localhost) і є сертифікат Let's Encrypt — копіює його в /etc/nginx/certs.
# 2) Інакше, якщо tls.crt/tls.key вже є у volume certs — залишає їх.
# 3) Інакше (локальна розробка/CI) генерує самопідписаний сертифікат.
#
# Увага: без `exit` — якщо файл не виконуваний (Windows), entrypoint його "source"-ить.

CERT_DIR="${CERT_DIR:-/etc/nginx/certs}"
TLS_DOMAIN="${TLS_DOMAIN:-localhost}"
LETSENCRYPT_DIR="${LETSENCRYPT_DIR:-/etc/letsencrypt}"
LE_CERT="${LETSENCRYPT_DIR}/live/${TLS_DOMAIN}/fullchain.pem"
LE_KEY="${LETSENCRYPT_DIR}/live/${TLS_DOMAIN}/privkey.pem"

if [ "$TLS_DOMAIN" != "localhost" ] && [ -s "$LE_CERT" ] && [ -s "$LE_KEY" ]; then
    mkdir -p "$CERT_DIR"
    cp "$LE_CERT" "$CERT_DIR/tls.crt"
    cp "$LE_KEY" "$CERT_DIR/tls.key"
    chmod 600 "$CERT_DIR/tls.key"
    echo "10-self-signed-cert: застосовано сертифікат Let's Encrypt для ${TLS_DOMAIN}"
elif [ -s "$CERT_DIR/tls.crt" ] && [ -s "$CERT_DIR/tls.key" ]; then
    echo "10-self-signed-cert: сертифікат уже є, пропускаю"
else
    if ! command -v openssl >/dev/null 2>&1; then
        for _attempt in 1 2 3 4 5; do
            if apk add --no-cache openssl >/dev/null; then
                break
            fi
            echo "10-self-signed-cert: повтор спроби встановлення openssl (${_attempt}/5)..." >&2
            sleep 3
        done
    fi
    command -v openssl >/dev/null 2>&1 || {
        echo "10-self-signed-cert: ПОМИЛКА — не вдалося встановити openssl" >&2
    }
    if command -v openssl >/dev/null 2>&1; then
        mkdir -p "$CERT_DIR"
        if openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
            -keyout "$CERT_DIR/tls.key" -out "$CERT_DIR/tls.crt" \
            -subj "/CN=${TLS_DOMAIN}" \
            -addext "subjectAltName=DNS:${TLS_DOMAIN},DNS:localhost,IP:127.0.0.1" 2>/dev/null; then
            chmod 600 "$CERT_DIR/tls.key"
            echo "10-self-signed-cert: створено самопідписаний сертифікат у $CERT_DIR (CN=${TLS_DOMAIN})"
        else
            echo "10-self-signed-cert: ПОМИЛКА генерації сертифіката" >&2
        fi
    fi
fi
