#!/usr/bin/env bash
#
# backup_db.sh — резервна копія PostgreSQL із контейнера `db` (docker compose).
#
# Використання: ./scripts/backup_db.sh [директорія_для_бекапів]   (за замовчуванням ./backups)
# Змінна KEEP=N — скільки останніх копій зберігати (за замовчуванням 7, решта видаляється).
#
# Створює файл db_YYYY-MM-DD_HHMMSS.sql.gz (plain SQL з --clean --if-exists),
# перевіряє, що архів цілий і не порожній, і ротує старі копії.
# Запускати з кореня проєкту (де лежить docker-compose.yml).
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

# Змінні POSTGRES_* беруться всередині контейнера db, тож .env на хості не потрібен
if ! docker compose exec -T db sh -c \
    'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' \
    | gzip > "$FILE"; then
    rm -f "$FILE"
    die "pg_dump завершився з помилкою (чи запущено стек: docker compose up -d?)."
fi

gzip -t "$FILE" || { rm -f "$FILE"; die "архів пошкоджено."; }
[[ $(gzip -dc "$FILE" | wc -c) -gt 0 ]] || { rm -f "$FILE"; die "бекап порожній."; }

log "Готово: $FILE ($(du -h "$FILE" | cut -f1))"

# Ротація: залишаємо KEEP найновіших (імена файлів генеруємо самі — ls безпечний)
# shellcheck disable=SC2012
mapfile -t OLD < <(ls -1t "$BACKUP_DIR"/db_*.sql.gz 2>/dev/null | tail -n +"$((KEEP + 1))")
for f in "${OLD[@]}"; do
    rm -f -- "$f"
    log "Видалено старий бекап: $f"
done
