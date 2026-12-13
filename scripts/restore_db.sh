#!/usr/bin/env bash
#
# restore_db.sh — відновлення PostgreSQL з бекапу, створеного backup_db.sh.
#
# Використання: ./scripts/restore_db.sh [-y] <файл.sql.gz>
#   -y  не питати підтвердження (для автоматизації/CI)
#
# УВАГА: поточні дані в базі буде замінено вмістом бекапу.

set -euo pipefail

ASSUME_YES=0
while getopts ":y" opt; do
    case "$opt" in
        y) ASSUME_YES=1 ;;
        *) echo "Використання: $(basename "$0") [-y] <файл.sql.gz>" >&2; exit 1 ;;
    esac
done
shift $((OPTIND - 1))

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
die() { log "ПОМИЛКА: $*" >&2; exit 1; }

[[ $# -eq 1 ]] || die "Використання: $(basename "$0") [-y] <файл.sql.gz>"
FILE="$1"
[[ -f "$FILE" ]] || die "Файл '$FILE' не знайдено."
gzip -t "$FILE" || die "'$FILE' не є цілим gzip-архівом."

if [[ -f "${FILE}.sha256" ]]; then
    EXPECTED_HASH=$(awk '{print $1}' "${FILE}.sha256")
    ACTUAL_HASH=$(sha256sum "$FILE" | awk '{print $1}')
    [[ "$EXPECTED_HASH" == "$ACTUAL_HASH" ]] || die "Контрольна сума SHA-256 не збігається для '$FILE'."
    log "Контрольна сума SHA-256 підтверджена."
fi

if [[ $ASSUME_YES -ne 1 ]]; then
    read -r -p "Дані в базі буде ЗАМІНЕНО вмістом '$FILE'. Продовжити? [y/N] " answer
    [[ "$answer" =~ ^[yY]$ ]] || die "Скасовано."
fi

log "Відновлюю з $FILE ..."
gzip -dc "$FILE" | docker compose exec -T db sh -c \
    'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' >/dev/null
log "Готово."
