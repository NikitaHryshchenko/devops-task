#!/usr/bin/env bash
#
# verify_backup.sh — автоматична перевірка відновлення бекапу в ізольованому
# тимчасовому контейнері PostgreSQL (не зачіпає робочу БД).
#
# Використання: ./scripts/verify_backup.sh [файл.sql.gz]
#   Якщо файл не вказано, перевіряється найновіший db_*.sql.gz у ./backups.
#
# Cron (щонеділі о 04:00):
#   0 4 * * 0 cd /opt/devops-task && ./scripts/verify_backup.sh >> /var/log/verify_backup.log 2>&1

set -euo pipefail

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
die() { log "ПОМИЛКА: $*" >&2; exit 1; }

if [[ $# -ge 1 ]]; then
    FILE="$1"
else
    # shellcheck disable=SC2012
    FILE=$(ls -1t ./backups/db_*.sql.gz 2>/dev/null | head -n 1 || true)
    [[ -n "$FILE" ]] || die "У ./backups не знайдено жодного бекапу db_*.sql.gz."
fi

[[ -f "$FILE" ]] || die "Файл '$FILE' не знайдено."
gzip -t "$FILE" || die "'$FILE' пошкоджено."

if [[ -f "${FILE}.sha256" ]]; then
    EXPECTED_HASH=$(awk '{print $1}' "${FILE}.sha256")
    ACTUAL_HASH=$(sha256sum "$FILE" | awk '{print $1}')
    [[ "$EXPECTED_HASH" == "$ACTUAL_HASH" ]] || die "Контрольна сума SHA-256 не збігається."
fi

CID=""
cleanup() {
    if [[ -n "$CID" ]]; then
        docker rm -f "$CID" >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT

log "Запускаю тимчасовий PostgreSQL для перевірки '$FILE'..."
CID=$(docker run -d --rm \
    -e POSTGRES_USER=verify \
    -e POSTGRES_PASSWORD=verify \
    -e POSTGRES_DB=verifydb \
    postgres:16-alpine)

for i in $(seq 1 30); do
    # Перевіряємо через TCP 127.0.0.1 і SELECT 1: під час тимчасової ініціалізації
    # Postgres слухає лише Unix-сокет і БД verifydb ще не створена.
    if docker exec -e PGPASSWORD=verify "$CID" \
        psql -h 127.0.0.1 -U verify -d verifydb -tAc "SELECT 1" >/dev/null 2>&1; then
        break
    fi
    [[ "$i" -eq 30 ]] && die "Тимчасовий PostgreSQL не стартував."
    sleep 1
done

log "Відновлюю бекап у тимчасову БД..."
gzip -dc "$FILE" | docker exec -i "$CID" psql -v ON_ERROR_STOP=1 -q -U verify -d verifydb >/dev/null

VISITS=$(docker exec "$CID" psql -tAc "SELECT count(*) FROM visits;" -U verify -d verifydb)
REV=$(docker exec "$CID" psql -tAc "SELECT version_num FROM alembic_version;" -U verify -d verifydb 2>/dev/null || echo "legacy")

log "Перевірка успішна: таблиця visits має ${VISITS} запис(ів), ревізія Alembic: ${REV}."
