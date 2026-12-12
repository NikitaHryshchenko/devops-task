# DevOps тестове завдання

[![CI/CD](https://github.com/NikitaHryshchenko/devops-task/actions/workflows/ci.yml/badge.svg)](https://github.com/NikitaHryshchenko/devops-task/actions/workflows/ci.yml)

Flask-додаток із PostgreSQL за Nginx (HTTP і HTTPS), повністю в Docker. До нього додано скрипти архівування логів і бекапів БД, CI/CD у GitHub Actions з публікацією образу в GitHub Container Registry, Makefile та моніторинг (Prometheus + Alertmanager + Grafana).

Опублікований образ: `ghcr.io/nikitahryshchenko/devops-task:latest`

| Завдання | Що зроблено | Де |
|---|---|---|
| 1. Docker | multi-stage Dockerfile, compose (web + PostgreSQL + Nginx), `.dockerignore`, порт 8080 | `Dockerfile`, `docker-compose.yml`, `nginx/` |
| 2. Автоматизація | Bash-скрипт архівування `.log` (параметри `-d`, `-n`) + скрипти бекапу/відновлення БД | `scripts/` |
| 3. CI/CD | лінтери → тести → збірка → сканування → smoke-тести → публікація в GHCR | `.github/workflows/ci.yml` |
| 4. Додатково | **a)** healthcheck + restart + autoheal, **b)** Makefile, **c)** Prometheus + Alertmanager + Grafana | розділ «Завдання 4» |

---

## Швидкий старт

**Потрібно:** Docker з Compose v2.17+ (Docker Desktop на Windows/macOS). Git і `make` — необов'язково (проєкт можна завантажити архівом без Git; `make` на Windows: `winget install ezwinports.make`).

### 1. Завантажити проєкт

**Варіант А — без Git (найшвидше, архівом):**
- **Браузер:** [завантажити ZIP-архів](https://github.com/NikitaHryshchenko/devops-task/archive/refs/heads/main.zip) (або на GitHub **Code → Download ZIP**), розпакувати й перейти в теку `devops-task-main`.
- **Linux / macOS (`curl`):**
  ```bash
  curl -fsSL https://github.com/NikitaHryshchenko/devops-task/archive/refs/heads/main.tar.gz | tar -xz
  cd devops-task-main
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-WebRequest -Uri https://github.com/NikitaHryshchenko/devops-task/archive/refs/heads/main.zip -OutFile devops-task.zip
  Expand-Archive devops-task.zip -DestinationPath .
  cd devops-task-main
  ```

**Варіант Б — через Git (поверхневе клонування без історії або повне):**
```bash
git clone --depth 1 https://github.com/NikitaHryshchenko/devops-task.git
cd devops-task
```

### 2. Налаштувати `.env` і запустити

```bash
cp .env.example .env                    # ОБОВ'ЯЗКОВО; потім змініть паролі в .env
docker compose up -d --build --wait     # або: make up
```

Без `.env` compose не стартує і підкаже, що саме задати: паролів «за замовчуванням» немає. Для пароля використовуйте літери й цифри, наприклад `openssl rand -hex 16`.

| Адреса | Що там |
|---|---|
| http://localhost:8080 | додаток (кожен запит збільшує лічильник у PostgreSQL) |
| https://localhost:8443 | той самий додаток по HTTPS (самопідписаний сертифікат, браузер попередить) |
| http://localhost:8080/health | стан додатку і зв'язку з БД |
| http://localhost:9090 | Prometheus (лише з `make monitoring`) |
| http://localhost:9093 | Alertmanager (лише з `make monitoring`) |
| http://localhost:3000 | Grafana, логін і пароль із `.env` (лише з `make monitoring`) |

Запуск уже опублікованого образу замість локальної збірки:
```bash
WEB_IMAGE=ghcr.io/nikitahryshchenko/devops-task:latest docker compose up -d --no-build --wait
```

Зупинка: `docker compose down` (дані БД зберігаються) або `docker compose down -v` (з видаленням даних).

---

## Структура репозиторію

```
.
├── .github/
│   ├── workflows/ci.yml            # CI/CD пайплайн (Завдання 3)
│   └── dependabot.yml              # автооновлення залежностей
├── app/
│   ├── app.py                      # Flask: /, /health, /metrics
│   ├── migrate.py                  # раннер SQL-міграцій
│   ├── migrations/                 # 001_*.sql, 002_*.sql
│   ├── gunicorn.conf.py            # конфіг gunicorn (воркери, preload, метрики)
│   └── requirements.txt
├── tests/                          # pytest: unit + інтеграційні (з PostgreSQL)
├── monitoring/                     # Завдання 4c
│   ├── prometheus/                 # prometheus.yml, alerts.yml, alerts_test.yml
│   ├── alertmanager/alertmanager.yml
│   └── grafana/                    # provisioning + dashboards/app.json
├── nginx/
│   ├── nginx.conf                  # сервери HTTP (80) і HTTPS (443)
│   ├── locations.inc               # спільні location-и та заголовки безпеки
│   └── 10-self-signed-cert.sh      # генерує сертифікат при першому старті
├── scripts/
│   ├── archive_logs.sh             # Завдання 2: архівування старих логів
│   ├── backup_db.sh                # бекап PostgreSQL з ротацією
│   └── restore_db.sh               # відновлення з бекапу
├── Dockerfile                      # builder -> test -> runtime, non-root, HEALTHCHECK
├── docker-compose.yml              # db + web + nginx + autoheal; профіль monitoring
├── Makefile                        # Завдання 4b
├── pyproject.toml                  # налаштування pytest і ruff
├── requirements-dev.txt            # pytest, ruff
├── .env.example  .dockerignore  .gitignore  .gitattributes  .editorconfig
└── README.md
```

### Як влаштовано

```
браузер ─:8080 (HTTP) / :8443 (HTTPS)─> nginx ──> web (gunicorn, Flask) ──> db (PostgreSQL)
                                                        ▲                       ▲
                          prometheus ───────────────────┘   postgres-exporter ──┘
                           │    └──> alertmanager
                        grafana :3000                       autoheal ──(Docker API)──> перезапуск unhealthy
```

* Назовні опубліковано лише Nginx (8080, 8443) і, з профілем `monitoring`, Prometheus, Alertmanager та Grafana. `web` і `db` доступні тільки всередині мережі `backend`.
* Сервіси стартують у правильному порядку: `depends_on` з `condition: service_healthy` (db → web → nginx).
* Образ має три stage: `builder` (залежності), `test` (ruff + pytest, лише для перевірки) і `runtime` (фінальний, мінімальний).

---

## Команди

| Make | Без make | Що робить |
|---|---|---|
| `make` | — | довідка по командах |
| `make build` | `docker compose build` | зібрати образ |
| `make up` | `docker compose up -d --build --wait` | запустити стек і дочекатися healthy |
| `make monitoring` | `docker compose --profile monitoring up -d --build --wait` | стек + Prometheus + Alertmanager + Grafana |
| `make down` | `docker compose --profile monitoring down` | зупинити (дані зберігаються) |
| `make restart` | — | `down` + `up` |
| `make ps` | `docker compose --profile monitoring ps` | статуси і healthcheck |
| `make logs` / `make logs s=web` | `docker compose logs -f web` | логи всіх / одного сервісу |
| `make shell` | `docker compose exec web sh` | shell у контейнері |
| `make smoke` | `curl localhost:8080/health` | швидка перевірка запущеного стеку |
| `make test` | `docker build --target test .` | ruff + pytest у Docker-образі |
| `make lint` | — | shellcheck, hadolint, promtool, перевірка compose (через Docker) |
| `make backup` | `./scripts/backup_db.sh` | резервна копія БД у `./backups` |
| `make restore f=<файл>` | `./scripts/restore_db.sh <файл>` | відновити БД з бекапу |
| `make clean` | `docker compose --profile monitoring down -v` | видалити контейнери, volumes і локальний образ |

---

## Завдання 2. Скрипти

### Архівування старих логів

`scripts/archive_logs.sh` рекурсивно шукає у вказаній директорії всі `*.log`, старші за 7 днів, і пакує їх у `logs_YYYY-MM-DD.tar.gz` у тій самій директорії. Потім перевіряє архів (`gzip -t` і кількість файлів) і **лише після цього** видаляє оригінали. Усі дії пишуться в лог із часовою міткою.

```bash
./scripts/archive_logs.sh [-d ДНІ] [-n] <директорія>
#   -d ДНІ  поріг віку (за замовчуванням 7)
#   -n      сухий запуск: показати, що буде заархівовано, нічого не змінюючи
```

Швидкий тест:
```bash
mkdir -p /tmp/logtest/sub
touch -d '10 days ago' /tmp/logtest/old.log "/tmp/logtest/sub/old file.log"
touch /tmp/logtest/new.log
./scripts/archive_logs.sh -n /tmp/logtest     # сухий запуск
./scripts/archive_logs.sh /tmp/logtest        # справжній запуск
ls /tmp/logtest                               # залишились new.log та logs_<дата>.tar.gz
```

Щоденний запуск через cron (о 03:00):
```
0 3 * * * /opt/devops-task/scripts/archive_logs.sh /var/log/myapp >> /var/log/archive_logs.log 2>&1
```

| Код виходу | Значення |
|---|---|
| `0` | успіх або нічого архівувати |
| `1` | невірні аргументи |
| `2` | директорії не існує |
| `3` | немає прав |
| `4` | помилка архівування (оригінали не видаляються) |
| `5` | частину файлів не вдалося видалити |

### Бекап і відновлення БД

```bash
./scripts/backup_db.sh [директорія]      # за замовчуванням ./backups; KEEP=7 — скільки копій зберігати
./scripts/restore_db.sh [-y] <файл.sql.gz>
```

Бекап — це `pg_dump` із контейнера `db`, стиснутий gzip. Скрипт перевіряє, що архів цілий і не порожній, і видаляє найстаріші копії понад `KEEP`. Відновлення замінює поточні дані вмістом бекапу і перед цим питає підтвердження (`-y` — без питання). Cron: `0 2 * * * cd /opt/devops-task && ./scripts/backup_db.sh >> /var/log/backup_db.log 2>&1`.

---

## Завдання 3. CI/CD (GitHub Actions + GHCR)

Файл пайплайну — `.github/workflows/ci.yml`. Він запускається на push у `main`/`master`, на git-теги `v*`, на pull request (без публікації) і вручну (`workflow_dispatch`).

| Job | Що робить |
|---|---|
| `lint` | ShellCheck усіх скриптів, Hadolint Dockerfile, валідація `docker-compose.yml`, `prometheus.yml`, `alertmanager.yml`, unit-тести правил алертів (`promtool test rules`), функціональний тест `archive_logs.sh` |
| `test` | ruff + pytest: unit-тести і інтеграційні з реальним PostgreSQL (service container), ті самі тести всередині Docker-образу (`--target test`) |
| `build-test-publish` | **a)** збірка образу → сканування Trivy → **b)** тести стеку → **c)** публікація в GHCR. Запускається лише після успішних `lint` і `test` |

**Тести стеку** (образ підставляється в compose через `WEB_IMAGE`, паролі в CI генеруються випадково):
- `/health` через Nginx повертає `{"status":"ok"}`, те саме по HTTPS (8443) із заголовком HSTS;
- лічильник `visits` зростає між двома запитами, тобто запис у БД працює;
- `web` і `nginx` мають статус `healthy`, `autoheal` запущений;
- `/metrics` закритий назовні (403), але працює всередині мережі;
- **бекап і відновлення:** після `restore` лічильник повертається до стану бекапу;
- **моніторинг:** усі targets у Prometheus `up`, 4 правила алертів завантажені, Alertmanager і Grafana живі, дашборд на місці;
- **autoheal:** зупиняємо БД → `web` стає `unhealthy` → autoheal перезапускає контейнер.

Якщо тест падає, у лог виводяться логи всіх контейнерів, а образ не публікується.

**Сканування Trivy** працює у режимі «лише звіт» (не блокує пайплайн), бо у базових образах часто є вразливості без виправлення. Щоб блокувати збірку, змініть `exit-code` на `"1"`.

**Публікація.** Відбувається лише на push (гілка або тег), не на PR. Логін у `ghcr.io` використовує секрет `GHCR_TOKEN` (персональний токен зі scope `write:packages`), а якщо його немає, то вбудований `GITHUB_TOKEN`. Теги образу:

| Подія | Теги |
|---|---|
| push у `main` | `latest`, `sha-<коміт>` |
| git tag `v1.2.3` | `1.2.3`, `1.2`, `sha-<коміт>` |

```bash
git tag v1.0.0 && git push origin v1.0.0     # випустити версію
docker pull ghcr.io/nikitahryshchenko/devops-task:latest
```

Dependabot щотижня відкриває PR з оновленнями GitHub Actions, Python-залежностей і базових Docker-образів.

---

## Завдання 4. Додаткова автоматизація

### a) Healthcheck і автоматичний restart

| Сервіс | Healthcheck | Restart |
|---|---|---|
| `db` | `pg_isready` | `unless-stopped` + autoheal |
| `web` | `HEALTHCHECK` у Dockerfile → `GET /health` (перевіряє і з'єднання з БД) | `unless-stopped` + autoheal |
| `nginx` | `GET /nginx-health` | `unless-stopped` + autoheal |
| `prometheus`, `alertmanager`, `grafana` | `/-/healthy`, `/-/healthy`, `/api/health` | `unless-stopped` |

`restart: unless-stopped` перезапускає контейнер лише тоді, коли процес завершився. Якщо контейнер живий, але `unhealthy`, його перезапускає сервіс **`autoheal`** (контейнери з міткою `autoheal=true`). Перевірка:
```bash
docker compose exec web sh -c "kill 1"   # завершуємо головний процес -> перезапустить restart policy
docker compose stop db                   # /health стає 503 -> web unhealthy -> перезапустить autoheal
docker compose logs autoheal             # видно, що саме перезапущено
docker compose start db
```
(`docker compose stop`/`kill` для самого контейнера не підходять як тест: вручну зупинені контейнери Docker не перезапускає.)

### b) Makefile

Див. розділ [Команди](#команди). Усі цілі — тонкі обгортки над `docker compose` і скриптами, тож кожну можна виконати і без `make`.

### c) Моніторинг: Prometheus + Alertmanager + Grafana

```bash
make monitoring        # або: docker compose --profile monitoring up -d --build --wait
```

* **Метрики додатку.** `app.py` віддає `/metrics` через `prometheus_client`: `http_requests_total{method, endpoint, status}` і гістограма `http_request_duration_seconds`. Gunicorn працює з кількома воркерами, тому використовується multiprocess-режим: Prometheus бачить суму з усіх процесів. Невідомі URL потрапляють в один label `unmatched`, щоб не роздувати кількість серій.
* **Метрики БД** збирає `postgres-exporter` (`pg_up`, кількість з'єднань тощо).
* **Алерти** (`monitoring/prometheus/alerts.yml`): `WebDown`, `PostgresDown`, `HighErrorRate` (5xx > 5%), `HighLatencyP95` (> 1 с). Для правил є unit-тести (`alerts_test.yml`), які CI запускає через `promtool test rules`. Alertmanager групує алерти й показує їх у UI; щоб отримувати сповіщення, додайте receiver у `alertmanager.yml` (приклад із webhook там закоментований).
* **Grafana** налаштовується автоматично через provisioning. Datasource і дашборд **«DevOps task — Flask + PostgreSQL»** з'являються одразу: статус додатку і БД, запити, RPS за endpoint, p50/p95, відповіді за статусом, з'єднання з PostgreSQL.
* Моніторинг винесено в compose-профіль `monitoring`, тому звичайний `docker compose up` його не запускає.

Щоб побачити графіки, згенеруйте трохи трафіку:
```bash
for i in $(seq 1 200); do curl -s localhost:8080/ > /dev/null; done
```

---

## Безпека, надійність і тести

* **Секрети.** Паролі лише в `.env` (він у `.gitignore`), значень за замовчуванням немає, compose без них не стартує. У CI паролі генеруються випадково для кожного запуску.
* **HTTPS.** Nginx слухає 443 із самопідписаним сертифікатом, який створюється при першому старті й зберігається у volume `certs`. Додаток на 8080 лишається доступним по HTTP, як вимагає завдання. Додано заголовки `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, HSTS (лише на HTTPS), `server_tokens off`.
* **Посилений контейнер `web`:** не root, `read_only` файлова система з `tmpfs` для `/tmp`, `cap_drop: ALL`, `no-new-privileges`.
* **Міграції БД.** Схема змінюється SQL-файлами в `app/migrations/`: застосовані версії записуються в `schema_migrations`, advisory lock захищає від одночасної міграції кількома процесами. Нову зміну схеми додавайте новим файлом `003_*.sql`.
* **Тести.** `pytest` перевіряє маршрути, метрики, раннер міграцій (unit, без БД) і справжні міграції на PostgreSQL (якщо задано `TEST_DATABASE_URL`). Локально: `make test` (в Docker) або
  ```bash
  pip install -r requirements-dev.txt && ruff check . && pytest -q
  ```

---

## Відомі обмеження і що можна покращити

* **Немає автоматичного деплою (CD).** Пайплайн збирає, тестує й публікує образ, але не розгортає його на сервері. Наступний крок: job з SSH/`docker compose pull && up -d` на VPS або Kubernetes.
* **Самопідписаний сертифікат.** Для публічного домену потрібен справжній сертифікат (Let's Encrypt / certbot або Traefik): замініть `tls.crt` і `tls.key` у volume `certs`.
* **Секрети в `.env`.** Це простіше за Docker secrets/Vault, але менш безпечно; для продакшену варто перейти на менеджер секретів. Пароль має бути без спецсимволів, бо потрапляє в URL підключення до БД.
* **autoheal має доступ до Docker API** (`/var/run/docker.sock`), тобто фактично до всього хоста. Використовуйте його лише на довірених машинах. У Kubernetes ту саму роль виконує liveness probe.
* **Бекапи лежать на тому самому хості.** Скрипт робить локальні копії з ротацією; для надійності їх треба копіювати в зовнішнє сховище (S3, інший сервер) і періодично перевіряти відновлення.
* **Trivy лише звітує.** Результати сканування не блокують збірку.
* **Моніторинг мінімальний.** Alertmanager не має receiver-а для реальних сповіщень, логи не централізовані (можна додати Loki + Promtail), Prometheus зберігає дані 7 днів.
* **Міграції без відкату.** Власний раннер застосовує файли лише вперед; для складних схем краще Alembic.
* **Скрипти логів і бекапів** розраховані на Linux (GNU `find`/`tar`, Bash). На Windows запускайте через Git Bash або WSL; `make` потрібно встановити окремо.
