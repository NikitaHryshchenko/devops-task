#!/bin/sh
# Періодично перевіряє оновлений сертифікат Let's Encrypt і перезавантажує Nginx без простою.
# Увага: без `exit` — якщо файл не виконуваний (Windows), entrypoint його "source"-ить.

TLS_DOMAIN="${TLS_DOMAIN:-localhost}"
CERT_DIR="${CERT_DIR:-/etc/nginx/certs}"
LETSENCRYPT_DIR="${LETSENCRYPT_DIR:-/etc/letsencrypt}"
LE_CERT="${LETSENCRYPT_DIR}/live/${TLS_DOMAIN}/fullchain.pem"
LE_KEY="${LETSENCRYPT_DIR}/live/${TLS_DOMAIN}/privkey.pem"

if [ "$TLS_DOMAIN" != "localhost" ]; then
    (
        while true; do
            sleep 43200
            if [ -s "$LE_CERT" ] && [ -s "$LE_KEY" ]; then
                if ! cmp -s "$LE_CERT" "$CERT_DIR/tls.crt" 2>/dev/null || \
                   ! cmp -s "$LE_KEY" "$CERT_DIR/tls.key" 2>/dev/null; then
                    cp "$LE_CERT" "$CERT_DIR/tls.crt"
                    cp "$LE_KEY" "$CERT_DIR/tls.key"
                    chmod 600 "$CERT_DIR/tls.key"
                    nginx -s reload >/dev/null 2>&1 || true
                    echo "20-letsencrypt-sync: сертифікат для ${TLS_DOMAIN} оновлено та nginx перезавантажено"
                fi
            fi
        done
    ) &
fi
