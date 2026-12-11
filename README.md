# DevOps тестове завдання

## Завдання 1. Docker: Flask + PostgreSQL + Nginx

## Структура
```
.
├── app/
│   ├── app.py
│   └── requirements.txt
├── nginx/nginx.conf
├── .github/workflows/
│   └── ci.yml              # Завдання 3
├── scripts/
│   └── archive_logs.sh     # Завдання 2
├── Dockerfile              # multi-stage (builder -> runtime)
├── docker-compose.yml      # web + db + nginx
├── .dockerignore
└── .env.example
```

## Запуск
```bash
cp .env.example .env        # необов'язково, є значення за замовчуванням
docker compose up --build -d
```

Додаток: http://localhost:8080  (кожен запит збільшує лічильник у PostgreSQL)
Перевірка: http://localhost:8080/health

## Корисні команди
```bash
docker compose ps           # статуси та healthcheck
docker compose logs -f web  # логи додатку
docker compose down         # зупинити (дані БД збережуться у volume)
docker compose down -v      # зупинити та видалити дані БД
```

## Завдання 2. Архівування старих логів

Скрипт `scripts/archive_logs.sh` знаходить у вказаній директорії (рекурсивно) усі `*.log` файли,
старші за 7 днів, пакує їх у `logs_YYYY-MM-DD.tar.gz` у тій самій директорії, перевіряє архів
і лише після цього видаляє оригінали. Усі дії пишуться в stdout з часовою міткою.

```bash
./scripts/archive_logs.sh /path/to/logs
```

Швидкий тест:
```bash
mkdir -p /tmp/logtest/sub
touch -d '10 days ago' /tmp/logtest/old.log "/tmp/logtest/sub/old file.log"
touch /tmp/logtest/new.log
./scripts/archive_logs.sh /tmp/logtest
ls /tmp/logtest            # залишились new.log та logs_<дата>.tar.gz
```

Запуск щодня через cron (о 03:00):
```
0 3 * * * /opt/devops-task/scripts/archive_logs.sh /var/log/myapp >> /var/log/archive_logs.log 2>&1
```

Коди виходу: `0` успіх / нічого архівувати, `1` невірні аргументи, `2` директорії не існує,
`3` немає прав, `4` помилка архівування (оригінали не видаляються), `5` частину файлів не вдалося видалити.

## Завдання 3. CI/CD (GitHub Actions + GitHub Container Registry)

Пайплайн: `.github/workflows/ci.yml`. Запускається на push у `main`/`master`,
на pull request (без публікації) та вручну (`workflow_dispatch`).

| Job | Що робить |
|-----|-----------|
| `script-test` | `shellcheck` + функціональний тест `scripts/archive_logs.sh` |
| `build-test-publish` | a) збірка образу → b) smoke-тест усього стеку → c) push у GHCR |

**a) Збірка.** `docker/build-push-action` збирає образ з `Dockerfile` (кеш шарів — GitHub Actions cache).

**b) Тест.** Зібраний образ підставляється в `docker-compose.yml` через змінну `WEB_IMAGE`,
стек (web + PostgreSQL + Nginx) піднімається з `docker compose up --wait`, після чого перевіряється:
- `GET http://localhost:8080/health` повертає `{"status":"ok"}` (тобто є зв'язок з БД);
- лічильник `visits` на `/` зростає між двома запитами (запис у PostgreSQL працює);
- статус Docker HEALTHCHECK контейнера `web` — `healthy`.

Якщо тест падає — у лог виводяться `docker compose logs`, образ не публікується.

**c) Публікація.** Лише для push (не для PR). Логін у `ghcr.io` через вбудований `GITHUB_TOKEN`
(додаткові секрети не потрібні, у job задано `permissions: packages: write`). Теги:
- `ghcr.io/<owner>/<repo>:latest` — для гілки за замовчуванням;
- `ghcr.io/<owner>/<repo>:sha-<короткий_sha>` — для кожного коміту.

Отримати образ:
```bash
docker pull ghcr.io/<owner>/<repo>:latest
```
Після першої публікації пакет за замовчуванням приватний: зробити публічним можна в
GitHub → Packages → пакет → Package settings → Change visibility.

Локально те саме, що робить CI:
```bash
docker build -t devops-task-web:ci .
WEB_IMAGE=devops-task-web:ci docker compose up -d --no-build --wait
curl http://localhost:8080/health
docker compose down -v
```
