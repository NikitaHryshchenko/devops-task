#!/usr/bin/env bash
#
# backup_db.sh — резервна копія PostgreSQL із контейнера `db` (docker compose)
# з контрольною сумою SHA-256, ротацією та опційним вивантаженням у зовнішнє сховище (S3 / SSH).
#
# Використання: ./scripts/backup_db.sh [директорія_для_бекапів]   (за замовчуванням ./backups)
# Змінні:
#   KEEP=7                      кількість останніх локальних копій
#   BACKUP_S3_BUCKET=...        S3-бакет для зовнішньої копії (опційно)
#   BACKUP_S3_PREFIX=backups    префікс ключа у бакеті
#   BACKUP_S3_ENDPOINT=...      кастомний S3 endpoint (MinIO, R2 тощо)
#   BACKUP_REMOTE_DEST=...      SSH-призначення user@host:/path (опційно)
#   BACKUP_SSH_KEY=...          шлях до SSH-ключа (опційно)
#   BACKUP_SSH_PORT=22          порт SSH (опційно)
#
# Cron (щодня о 02:00):
#   0 2 * * * cd /opt/devops-task && ./scripts/backup_db.sh >> /var/log/backup_db.log 2>&1

set -euo pipefail

BACKUP_DIR="${1:-./backups}"
KEEP="${KEEP:-7}"

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
die() { log "ПОМИЛКА: $*" >&2; exit 1; }

[[ "$KEEP" =~ ^[1-9][0-9]*$ ]] || die "KEEP має бути додатним цілим числом, отримано '$KEEP'."
mkdir -p "$BACKUP_DIR"

FILE="$BACKUP_DIR/db_$(date +%F_%H%M%S).sql.gz"
log "Створюю бекап: $FILE"

# Змінні POSTGRES_* беруться всередині контейнера db, тож .env/секрет на хості не потрібен
if ! docker compose exec -T db sh -c \
    'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --no-privileges' \
    | gzip > "$FILE"; then
    rm -f "$FILE"
    die "pg_dump завершився з помилкою (чи запущено стек: docker compose up -d?)."
fi

gzip -t "$FILE" || { rm -f "$FILE"; die "архів пошкоджено."; }
[[ $(gzip -dc "$FILE" | wc -c) -gt 0 ]] || { rm -f "$FILE"; die "бекап порожній."; }

sha256sum "$FILE" > "${FILE}.sha256"
log "Готово: $FILE ($(du -h "$FILE" | cut -f1))"

# --- Опційне копіювання у зовнішнє сховище (S3) ---
if [[ -n "${BACKUP_S3_BUCKET:-}" ]]; then
    PREFIX="${BACKUP_S3_PREFIX:-backups}"
    PREFIX="${PREFIX#/}"
    PREFIX="${PREFIX%/}"
    S3_BASE="s3://${BACKUP_S3_BUCKET}/${PREFIX}"
    AWS_ARGS=()
    [[ -n "${BACKUP_S3_ENDPOINT:-}" ]] && AWS_ARGS+=(--endpoint-url "$BACKUP_S3_ENDPOINT")

    if command -v aws >/dev/null 2>&1; then
        aws "${AWS_ARGS[@]}" s3 cp "$FILE" "${S3_BASE}/$(basename "$FILE")"
        aws "${AWS_ARGS[@]}" s3 cp "${FILE}.sha256" "${S3_BASE}/$(basename "$FILE").sha256"
    else
        ABS_DIR="$(cd "$BACKUP_DIR" && pwd)"
        FNAME="$(basename "$FILE")"
        docker run --rm \
            -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_DEFAULT_REGION \
            -v "${ABS_DIR}:/backups:ro" \
            amazon/aws-cli "${AWS_ARGS[@]}" s3 cp "/backups/${FNAME}" "${S3_BASE}/${FNAME}"
        docker run --rm \
            -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_DEFAULT_REGION \
            -v "${ABS_DIR}:/backups:ro" \
            amazon/aws-cli "${AWS_ARGS[@]}" s3 cp "/backups/${FNAME}.sha256" "${S3_BASE}/${FNAME}.sha256"
    fi
    log "Вивантажено в S3: ${S3_BASE}/$(basename "$FILE")"
fi

# --- Опційне копіювання на віддалений сервер (SSH) ---
if [[ -n "${BACKUP_REMOTE_DEST:-}" ]]; then
    SSH_PORT="${BACKUP_SSH_PORT:-22}"
    SCP_ARGS=(-P "$SSH_PORT" -o BatchMode=yes)
    [[ -n "${BACKUP_SSH_KEY:-}" ]] && SCP_ARGS+=(-i "$BACKUP_SSH_KEY")
    scp "${SCP_ARGS[@]}" "$FILE" "${FILE}.sha256" "$BACKUP_REMOTE_DEST/"
    log "Вивантажено на віддалений сервер: $BACKUP_REMOTE_DEST/"
fi

# Ротація локальних копій: залишаємо KEEP найновіших (імена файлів генеруємо самі)
# shellcheck disable=SC2012
mapfile -t OLD < <(ls -1t "$BACKUP_DIR"/db_*.sql.gz 2>/dev/null | tail -n +"$((KEEP + 1))")
for f in "${OLD[@]}"; do
    rm -f -- "$f" "${f}.sha256"
    log "Видалено старий бекап: $f"
done
