# DevOps тестове завдання

[![CI/CD](https://github.com/NikitaHryshchenko/devops-task/actions/workflows/ci.yml/badge.svg)](https://github.com/NikitaHryshchenko/devops-task/actions/workflows/ci.yml)

Flask-додаток із PostgreSQL за Nginx, повністю в Docker. До нього додано скрипт архівування логів, CI/CD у GitHub Actions з публікацією образу в GitHub Container Registry, а також Makefile і моніторинг (Prometheus + Grafana).

Опублікований образ: `ghcr.io/nikitahryshchenko/devops-task:latest`

| Завдання | Що зроблено | Де |
|---|---|---|
| 1. Docker | multi-stage Dockerfile, compose (web + PostgreSQL + Nginx), `.dockerignore`, порт 8080 | `Dockerfile`, `docker-compose.yml`, `nginx/` |
| 2. Автоматизація | Bash-скрипт архівування `.log` старших за 7 днів | `scripts/archive_logs.sh` |
| 3. CI/CD | збірка → тест → публікація в GHCR | `.github/workflows/ci.yml` |
| 4. Додатково | **a)** healthcheck + restart, **b)** Makefile, **c)** Prometheus + Grafana | див. розділ «Завдання 4» |

---

## Швидкий старт

**Потрібно:** Docker з Compose v2.17+ (Docker Desktop на Windows/macOS), Git. `make` — необов'язково (на Windows: `winget install ezwinports.make`).

```bash
git clone https://github.com/NikitaHryshchenko/devops-task.git
cd devops-task
cp .env.example .env              # необов'язково: є значення за замовчуванням
docker compose up -d --build --wait     # або: make up
```

| Адреса | Що там |
|---|---|
| http://localhost:8080 | додаток (кожен запит збільшує лічильник у PostgreSQL) |
| http://localhost:8080/health | стан додатку і зв'язку з БД |
| http://localhost:9090 | Prometheus (лише з `make monitoring`) |
| http://localhost:3000 | Grafana, логін `admin` / `admin` (лише з `make monitoring`) |

Запуск уже опублікованого образу замість локальної збірки:
```bash
WEB_IMAGE=ghcr.io/nikitahryshchenko/devops-task:latest docker compose up -d --no-build --wait
```

Зупинка: `docker compose down` (дані БД зберігаються) або `docker compose down -v` (з видаленням даних).

---

## Структура репозиторію

```
.
├── .github/workflows/ci.yml        # CI/CD пайплайн (Завдання 3)
├── app/
│   ├── app.py                      # Flask: /, /health, /metrics
│   ├── gunicorn.conf.py            # конфіг gunicorn (воркери, preload, метрики)
│   └── requirements.txt
├── monitoring/                     # Завдання 4c
│   ├── prometheus/prometheus.yml   # що і як часто збирати
│   └── grafana/
│       ├── provisioning/           # datasource і провайдер дашбордів
│       └── dashboards/app.json     # готовий дашборд
├── nginx/nginx.conf                # reverse proxy, закриває /metrics назовні
├── scripts/archive_logs.sh         # Завдання 2
├── Dockerfile                      # multi-stage (builder -> runtime), non-root, HEALTHCHECK
├── docker-compose.yml              # db + web + nginx; профіль monitoring
├── Makefile                        # Завдання 4b
├── .dockerignore
├── .env.example
└── README.md
```

### Як влаштовано

```
браузер ──:8080──> nginx ──> web (gunicorn, Flask) ──> db (PostgreSQL)
                                  ▲                       ▲
              prometheus ─────────┘   postgres-exporter ──┘
                  ▲
               grafana :3000
```

* Назовні опубліковано лише Nginx (8080) і, з профілем `monitoring`, Prometheus (9090) та Grafana (3000). `web` і `db` доступні тільки всередині мережі `backend`.
* Контейнер `web` працює від непривілейованого користувача. Залежності ставляться в окремому stage, тому у фінальному образі немає pip-кешу та інструментів збірки.
* Сервіси стартують у правильному порядку: `depends_on` з `condition: service_healthy` (db → web → nginx).

---

## Команди

| Make | Без make | Що робить |
|---|---|---|
| `make` | — | довідка по командах |
| `make build` | `docker compose build` | зібрати образ |
| `make up` | `docker compose up -d --build --wait` | запустити стек і дочекатися healthy |
| `make monitoring` | `docker compose --profile monitoring up -d --build --wait` | стек + Prometheus + Grafana |
| `make down` | `docker compose --profile monitoring down` | зупинити (дані зберігаються) |
| `make restart` | — | `down` + `up` |
| `make ps` | `docker compose --profile monitoring ps` | статуси і healthcheck |
| `make logs` / `make logs s=web` | `docker compose logs -f web` | логи всіх / одного сервісу |
| `make shell` | `docker compose exec web sh` | shell у контейнері |
| `make test` | `curl localhost:8080/health` | smoke-тест запущеного стеку |
| `make lint` | — | shellcheck + hadolint + перевірка compose (через Docker) |
| `make clean` | `docker compose --profile monitoring down -v` | видалити контейнери, volumes і локальний образ |

---

## Завдання 2. Архівування старих логів

Скрипт `scripts/archive_logs.sh` рекурсивно шукає у вказаній директорії всі `*.log`, старші за 7 днів, і пакує їх у `logs_YYYY-MM-DD.tar.gz` у тій самій директорії. Потім перевіряє архів (`gzip -t` і кількість файлів) і **лише після цього** видаляє оригінали. Усі дії пишуться в лог із часовою міткою.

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

Щоденний запуск через cron (о 03:00):
```
0 3 * * * /opt/devops-task/scripts/archive_logs.sh /var/log/myapp >> /var/log/archive_logs.log 2>&1
```

Коди виходу:

| Код | Значення |
|---|---|
| `0` | успіх або нічого архівувати |
| `1` | невірні аргументи |
| `2` | директорії не існує |
| `3` | немає прав |
| `4` | помилка архівування (оригінали не видаляються) |
| `5` | частину файлів не вдалося видалити |

---

## Завдання 3. CI/CD (GitHub Actions + GHCR)

Файл пайплайну — `.github/workflows/ci.yml`. Він запускається на push у `main`/`master`, на pull request (без публікації) і вручну (`workflow_dispatch`).

| Job | Кроки |
|---|---|
| `lint` | ShellCheck скрипта, Hadolint Dockerfile, валідація `docker-compose.yml` і `prometheus.yml` (promtool), функціональний тест `archive_logs.sh` |
| `build-test-publish` | **a)** збірка образу → **b)** тести → **c)** публікація в GHCR. Запускається лише після успішного `lint` |

**Збірка.** `docker/build-push-action` з кешем шарів у GitHub Actions cache.

**Тести.** Зібраний образ підставляється в compose через змінну `WEB_IMAGE`, і піднімається весь стек. Перевіряється таке:
- `/health` через Nginx повертає `{"status":"ok"}`;
- лічильник `visits` зростає між двома запитами, тобто запис у БД працює;
- Docker HEALTHCHECK контейнера `web` має статус `healthy`;
- `/metrics` закритий назовні (403), але працює всередині мережі;
- профіль `monitoring` піднімається, у Prometheus усі targets у стані `up`, метрики додатку збираються, Grafana бачить дашборд.

Якщо тест падає, у лог виводяться логи всіх контейнерів, а образ не публікується.

**Публікація.** Відбувається лише на push, не на PR. Логін у `ghcr.io` виконується вбудованим `GITHUB_TOKEN` з `permissions: packages: write`, тож окремі секрети не потрібні. Теги:
- `latest` — для гілки за замовчуванням;
- `sha-<короткий_sha>` — для кожного коміту.

```bash
docker pull ghcr.io/nikitahryshchenko/devops-task:latest
```

---

## Завдання 4. Додаткова автоматизація

### a) Healthcheck і автоматичний restart

| Сервіс | Healthcheck | Restart |
|---|---|---|
| `db` | `pg_isready` | `unless-stopped` |
| `web` | `HEALTHCHECK` у Dockerfile → `GET /health` (перевіряє і з'єднання з БД) | `unless-stopped` |
| `nginx` | `GET /nginx-health` | `unless-stopped` |
| `prometheus` | `GET /-/healthy` | `unless-stopped` |
| `grafana` | `GET /api/health` | `unless-stopped` |

Статуси видно в `make ps` (`healthy` / `unhealthy`). Перевірка автоматичного рестарту (саме через завершення процесу: `docker compose stop`/`kill` не підходять, бо вручну зупинені контейнери Docker не перезапускає):
```bash
docker compose exec web sh -c "kill 1"   # завершуємо головний процес (gunicorn)
docker compose ps                         # через кілька секунд web знову Up (health: starting -> healthy)
```

### b) Makefile

Див. розділ [Команди](#команди). Усі цілі — тонкі обгортки над `docker compose`, тож кожну можна виконати і без `make`.

### c) Моніторинг: Prometheus + Grafana

```bash
make monitoring        # або: docker compose --profile monitoring up -d --build --wait
```

* **Метрики додатку.** `app.py` віддає `/metrics` через `prometheus_client`:
  - `http_requests_total{method, endpoint, status}`;
  - `http_request_duration_seconds` (гістограма).

  Gunicorn працює з кількома воркерами, тому використовується multiprocess-режим (`PROMETHEUS_MULTIPROC_DIR`): Prometheus бачить суму з усіх процесів, а не дані випадкового воркера.
* **Метрики БД** збирає `postgres-exporter`: `pg_up`, кількість з'єднань та інше.
* **Grafana** налаштовується автоматично через provisioning. Datasource і дашборд **«DevOps task — Flask + PostgreSQL»** з'являються одразу. На дашборді:
  - статус додатку і БД;
  - кількість запитів;
  - RPS за endpoint;
  - час відповіді p50/p95;
  - відповіді за HTTP-статусом;
  - з'єднання з PostgreSQL.
* Моніторинг винесено в compose-профіль `monitoring`, тому звичайний `docker compose up` його не запускає.

Щоб побачити графіки, згенеруйте трохи трафіку:
```bash
for i in $(seq 1 200); do curl -s localhost:8080/ > /dev/null; done
```

---

## Відомі обмеження і що можна покращити

* **Restart не реагує на `unhealthy`.** `restart: unless-stopped` перезапускає контейнер лише тоді, коли процес завершився. Якщо контейнер живий, але `unhealthy`, Docker Compose його не перезапустить. У продакшені це роблять оркестратор (Kubernetes liveness probe, Docker Swarm) або сайдкар на кшталт `autoheal`.
* **Секрети.** Паролі передаються через `.env` і мають слабкі значення за замовчуванням (`change_me`, `admin`). Краще використовувати Docker secrets, Vault або секрети CI і не мати дефолтних паролів.
* **Немає HTTPS.** Nginx слухає лише HTTP. Для реального деплою потрібен TLS (Let's Encrypt / certbot або Traefik).
* **БД.** Немає бекапів volume `pgdata`. Схема створюється в коді (`CREATE TABLE IF NOT EXISTS`); краще перейти на міграції (Alembic).
* **Тести.** Є лише smoke- та інтеграційні перевірки в CI. Варто додати unit-тести (pytest) і сканування образу на вразливості (Trivy).
* **Версіонування.** Образ отримує теги `latest` і `sha-…`. Для релізів варто додати semver-теги з git tag. Деплою на сервер (CD) поки немає, лише публікація образу.
* **Моніторинг мінімальний.** Немає Alertmanager і правил алертів. Prometheus зберігає дані 7 днів. Логи не централізовані (можна додати Loki).
* **Скрипт логів.** Працює з GNU `find` і `tar`, тобто на Linux. Поріг у 7 днів зашитий у скрипт (можна винести в параметр). Архів створюється поруч із логами.
* **Windows.** `make` не встановлений за замовчуванням, а Bash-скрипт запускається через Git Bash або WSL.
