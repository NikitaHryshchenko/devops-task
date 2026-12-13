#!/bin/sh
# Динамічно додає зовнішні receiver-и (Webhook / Slack / Telegram) до alertmanager.yml,
# якщо відповідні змінні оточення задані в .env.
set -eu

BASE_CFG="/etc/alertmanager/alertmanager.yml"
RUNTIME_CFG="/tmp/alertmanager.runtime.yml"

cp "$BASE_CFG" "$RUNTIME_CFG"

if [ -n "${ALERT_WEBHOOK_URL:-}" ]; then
    export ALERT_WEBHOOK_URL
    awk '
    {
        target = "http://alert-webhook:9094/alerts"
        repl = ENVIRON["ALERT_WEBHOOK_URL"]
        while ((idx = index($0, target)) > 0) {
            $0 = substr($0, 1, idx - 1) repl substr($0, idx + length(target))
        }
        print
    }
    ' "$RUNTIME_CFG" > "${RUNTIME_CFG}.tmp" && mv "${RUNTIME_CFG}.tmp" "$RUNTIME_CFG"
fi

if [ -n "${SLACK_WEBHOOK_URL:-}" ]; then
    export SLACK_WEBHOOK_URL
    awk '
    /max_alerts: 20/ {
        print
        print "    slack_configs:"
        print "      - api_url: \"" ENVIRON["SLACK_WEBHOOK_URL"] "\""
        print "        send_resolved: true"
        print "        title: '\''[{{ .Status | toUpper }}] {{ .CommonLabels.alertname }}'\''"
        print "        text: '\''{{ range .Alerts }}{{ .Annotations.summary }} — {{ .Annotations.description }}{{ \"\\n\" }}{{ end }}'\''"
        next
    }
    { print }
    ' "$RUNTIME_CFG" > "${RUNTIME_CFG}.tmp" && mv "${RUNTIME_CFG}.tmp" "$RUNTIME_CFG"
fi

if [ -n "${TELEGRAM_BOT_TOKEN:-}" ] && [ -n "${TELEGRAM_CHAT_ID:-}" ]; then
    # Додаємо telegram_configs до critical-webhook та default-webhook через awk
    export TELEGRAM_BOT_TOKEN TELEGRAM_CHAT_ID
    awk '
    /max_alerts: 20/ {
        print
        print "    telegram_configs:"
        print "      - bot_token: \"" ENVIRON["TELEGRAM_BOT_TOKEN"] "\""
        print "        chat_id: " ENVIRON["TELEGRAM_CHAT_ID"]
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
