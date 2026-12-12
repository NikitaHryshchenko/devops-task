#!/usr/bin/env bash
#
# archive_logs.sh — архівує .log файли, старші за 7 днів, у tar.gz
# і видаляє оригінали після успішної перевірки архіву.
#
# Використання: ./archive_logs.sh [-d ДНІ] [-n] <шлях_до_директорії>
#   -d ДНІ  поріг віку файлів у днях (за замовчуванням 7)
#   -n      "сухий запуск": лише показати, що буде заархівовано, нічого не змінюючи
#   -h      довідка
#

set -euo pipefail

DAYS=7
DRY_RUN=0
SCRIPT_NAME="$(basename "$0")"
readonly SCRIPT_NAME

# --- Логування ---------------------------------------------------------------
log() {
    local level="$1"; shift
    printf '[%s] [%-5s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$level" "$*"
}
info()  { log INFO  "$@"; }
warn()  { log WARN  "$@" >&2; }
error() { log ERROR "$@" >&2; }

usage() {
    echo "Використання: $SCRIPT_NAME [-d ДНІ] [-n] <шлях_до_директорії>"
    echo "  -d ДНІ  поріг віку файлів у днях (за замовчуванням $DAYS)"
    echo "  -n      сухий запуск: нічого не архівувати і не видаляти"
    exit 1
}

# --- a) Перевірка аргументів -------------------------------------------------
while getopts ":d:nh" opt; do
    case "$opt" in
        d) DAYS="$OPTARG" ;;
        n) DRY_RUN=1 ;;
        h) usage ;;
        :) error "Опція -$OPTARG потребує значення."; usage ;;
        *) error "Невідома опція -$OPTARG."; usage ;;
    esac
done
shift $((OPTIND - 1))

[[ "$DAYS" =~ ^[0-9]+$ ]] || { error "Значення -d має бути цілим числом, отримано '$DAYS'."; usage; }
[[ $# -eq 1 ]] || { error "Потрібна рівно одна директорія."; usage; }

TARGET_DIR="${1%/}"

if [[ ! -d "$TARGET_DIR" ]]; then
    error "Директорія '$TARGET_DIR' не існує."
    exit 2
fi
if [[ ! -r "$TARGET_DIR" || ! -w "$TARGET_DIR" ]]; then
    error "Немає прав на читання/запис у '$TARGET_DIR'."
    exit 3
fi

info "Старт. Директорія: $TARGET_DIR, поріг віку: $DAYS днів."

# --- b) Пошук .log файлів старших за 7 днів ----------------------------------
# -mmin +N точно відповідає "старше 7*24 годин" (на відміну від -mtime +7,
# яке фактично означає "8 і більше днів").
# %P — шлях відносно TARGET_DIR, \0 — безпечно для імен з пробілами.
mapfile -d '' FILES < <(
    find "$TARGET_DIR" -type f -name '*.log' -mmin +$((DAYS * 24 * 60)) -printf '%P\0'
)

if [[ ${#FILES[@]} -eq 0 ]]; then
    info "Файлів .log старших за $DAYS днів не знайдено. Нічого робити."
    exit 0
fi

info "Знайдено файлів: ${#FILES[@]}"
for f in "${FILES[@]}"; do
    info "  -> $f ($(du -h "$TARGET_DIR/$f" | cut -f1))"
done

if [[ $DRY_RUN -eq 1 ]]; then
    info "Сухий запуск (-n): нічого не архівую і не видаляю."
    exit 0
fi

# --- c) Архівування ----------------------------------------------------------
ARCHIVE="$TARGET_DIR/logs_$(date +%F).tar.gz"
if [[ -e "$ARCHIVE" ]]; then
    ARCHIVE="$TARGET_DIR/logs_$(date +%F_%H%M%S).tar.gz"
    warn "Архів за сьогодні вже існує, використовую нову назву: $(basename "$ARCHIVE")"
fi

# Якщо щось піде не так — прибираємо неповний архів
cleanup_on_error() {
    error "Помилка під час архівування. Оригінальні файли НЕ видалено."
    [[ -f "$ARCHIVE" ]] && rm -f "$ARCHIVE" && warn "Видалено неповний архів $ARCHIVE"
    exit 4
}
trap cleanup_on_error ERR

info "Створюю архів: $ARCHIVE"
printf '%s\0' "${FILES[@]}" | tar -czf "$ARCHIVE" -C "$TARGET_DIR" --null -T -

# Перевірка цілісності архіву
info "Перевіряю цілісність архіву..."
gzip -t "$ARCHIVE"
ARCHIVED_COUNT=$(tar -tzf "$ARCHIVE" | wc -l)

if [[ "$ARCHIVED_COUNT" -ne "${#FILES[@]}" ]]; then
    error "У архіві $ARCHIVED_COUNT файлів, очікувалось ${#FILES[@]}."
    cleanup_on_error
fi

trap - ERR
info "Архів створено успішно: $(du -h "$ARCHIVE" | cut -f1), файлів: $ARCHIVED_COUNT"

# --- d) Видалення оригіналів -------------------------------------------------
DELETED=0
FAILED=0
for f in "${FILES[@]}"; do
    if rm -f -- "$TARGET_DIR/$f"; then
        info "Видалено: $f"
        DELETED=$((DELETED + 1))
    else
        warn "Не вдалося видалити: $f"
        FAILED=$((FAILED + 1))
    fi
done

# --- Підсумок ----------------------------------------------------------------
info "Готово. Заархівовано: $ARCHIVED_COUNT, видалено: $DELETED, помилок: $FAILED"
info "Архів: $ARCHIVE"

[[ $FAILED -eq 0 ]] || exit 5
