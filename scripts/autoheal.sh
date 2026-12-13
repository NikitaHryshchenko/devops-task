#!/bin/sh
# autoheal.sh — перезапуск unhealthy-контейнерів через обмежений docker-socket-proxy
# без прямого доступу до /var/run/docker.sock.
set -eu

DOCKER_PROXY_URL="${DOCKER_PROXY_URL:-http://docker-proxy:2375}"
AUTOHEAL_CONTAINER_LABEL="${AUTOHEAL_CONTAINER_LABEL:-autoheal}"
AUTOHEAL_START_PERIOD="${AUTOHEAL_START_PERIOD:-30}"
AUTOHEAL_INTERVAL="${AUTOHEAL_INTERVAL:-10}"
AUTOHEAL_DEFAULT_STOP_TIMEOUT="${AUTOHEAL_DEFAULT_STOP_TIMEOUT:-10}"
CURL_TIMEOUT="${CURL_TIMEOUT:-30}"

STOP=0
trap 'STOP=1' TERM INT

if [ "$AUTOHEAL_START_PERIOD" -gt 0 ]; then
    echo "autoheal: очікування ${AUTOHEAL_START_PERIOD}с перед початком моніторингу (proxy: ${DOCKER_PROXY_URL})"
    sleep "$AUTOHEAL_START_PERIOD" &
    wait $! || true
fi

if [ "$AUTOHEAL_CONTAINER_LABEL" = "all" ]; then
    FILTERS='{"health":["unhealthy"]}'
else
    FILTERS="{\"health\":[\"unhealthy\"],\"label\":[\"${AUTOHEAL_CONTAINER_LABEL}=true\"]}"
fi

while [ "$STOP" -eq 0 ]; do
    RESPONSE=$(curl --max-time "$CURL_TIMEOUT" -fsS -G \
        --data-urlencode "filters=${FILTERS}" \
        "${DOCKER_PROXY_URL}/containers/json" 2>/dev/null || true)

    if [ -n "$RESPONSE" ]; then
        STOP_TIMEOUT_EXPR=".Labels[\"autoheal.stop.timeout\"] // ${AUTOHEAL_DEFAULT_STOP_TIMEOUT}"
        echo "$RESPONSE" | jq -r "foreach .[] as \$c ([]; []; \$c | .Id, .Names[0], .State, ${STOP_TIMEOUT_EXPR})" | \
        while IFS= read -r CONTAINER_ID && IFS= read -r CONTAINER_NAME && IFS= read -r CONTAINER_STATE && IFS= read -r TIMEOUT; do
            SHORT_ID=$(printf '%s' "$CONTAINER_ID" | cut -c1-12)
            NOW=$(date '+%Y-%m-%d %H:%M:%S')
            if [ "$CONTAINER_NAME" = "null" ] || [ -z "$CONTAINER_NAME" ]; then
                echo "$NOW Контейнер ${SHORT_ID} не знайдено — пропуск" >&2
            elif [ "$CONTAINER_STATE" = "restarting" ]; then
                echo "$NOW Контейнер ${CONTAINER_NAME} (${SHORT_ID}) вже перезапускається"
            else
                echo "$NOW Контейнер ${CONTAINER_NAME} (${SHORT_ID}) unhealthy — перезапуск (timeout=${TIMEOUT}s)"
                if ! curl --max-time "$CURL_TIMEOUT" -fsS -X POST \
                    "${DOCKER_PROXY_URL}/containers/${CONTAINER_ID}/restart?t=${TIMEOUT}" >/dev/null; then
                    echo "$NOW Помилка перезапуску ${CONTAINER_NAME} (${SHORT_ID})" >&2
                fi
            fi
        done
    fi

    sleep "$AUTOHEAL_INTERVAL" &
    wait $! || true
done
