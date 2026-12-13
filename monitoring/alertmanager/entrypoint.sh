#!/bin/sh
# Динамічно додає зовнішні receiver-и (Webhook / Slack / Telegram) до alertmanager.yml,
# якщо відповідні змінні оточення задані в .env.
set -eu

BASE_CFG="/etc/alertmanager/alertmanager.yml"
RUNTIME_CFG="/tmp/alertmanager.runtime.yml"

cp "$BASE_CFG" "$RUNTIME_CFG"

if [ -n "${ALERT_WEBHOOK_URL:-}" ]; then
    sed -i "s|http://alert-webhook:9094/alerts|${ALERT_WEBHOOK_URL}|g" "$RUNTIME_CFG"
fi

if [ -n "${SLACK_WEBHOOK_URL:-}" ]; then
    cat >> "$RUNTIME_CFG" <<EOF
    slack_configs:
      - api_url: "${SLACK_WEBHOOK_URL}"
        send_resolved: true
        title: '[{{ .Status | toUpper }}] {{ .CommonLabels.alertname }}'
        text: '{{ range .Alerts }}{{ .Annotations.summary }} — {{ .Annotations.description }}{{ "\n" }}{{ end }}'
EOF
fi

if [ -n "${TELEGRAM_BOT_TOKEN:-}" ] && [ -n "${TELEGRAM_CHAT_ID:-}" ]; then
    # Додаємо telegram_configs до critical-webhook та default-webhook через awk
    awk -v token="$TELEGRAM_BOT_TOKEN" -v chat="$TELEGRAM_CHAT_ID" '
    /max_alerts: 20/ {
        print
        print "    telegram_configs:"
        print "      - bot_token: \"" token "\""
        print "        chat_id: " chat
        print "        send_resolved: true"
        next
    }
    { print }
    ' "$RUNTIME_CFG" > "${RUNTIME_CFG}.tmp" && mv "${RUNTIME_CFG}.tmp" "$RUNTIME_CFG"
fi

exec /bin/alertmanager \
    --config.file="$RUNTIME_CFG" \
    --storage.path=/alertmanager \
    "$@"
