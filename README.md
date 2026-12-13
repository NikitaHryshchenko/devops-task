# DevOps тестове завдання

[![CI/CD](https://github.com/NikitaHryshchenko/devops-task/actions/workflows/ci.yml/badge.svg)](https://github.com/NikitaHryshchenko/devops-task/actions/workflows/ci.yml)

Flask-додаток із PostgreSQL за Nginx (HTTP і HTTPS), повністю в Docker та з готовими маніфестами Kubernetes. Включає скрипти архівування логів і бекапів БД (Bash і кросплатформний Python), міграції Alembic з відкатом, Docker Secrets, ізольований `docker-socket-proxy` для `autoheal`, Let's Encrypt (Certbot), CI/CD із блокуючим Trivy-скануванням і автодеплоєм, а також розширений стек моніторингу та централізованих логів (Prometheus + Alertmanager + Webhook + Grafana + Loki + Promtail).

Опублікований образ: `ghcr.io/nikitahryshchenko/devops-task:latest`

| Завдання | Що зроблено | Де |
|---|---|---|
| 1. Docker | multi-stage Dockerfile (з оновленням CVE), compose (web + PostgreSQL + Nginx), `.dockerignore`, порт 8080 | `Dockerfile`, `docker-compose.yml`, `docker-compose.secrets.yml`, `nginx/` |
| 2. Автоматизація | Bash і кросплатформні Python-скрипти архівування `.log`, бекапу/відновлення, S3/SSH-вивантаження та перевірки відновлення | `scripts/` |
| 3. CI/CD | лінтери → тести (Alembic + PostgreSQL) → збірка → блокуючий Trivy → smoke/monitoring/autoheal тести → публікація в GHCR → CD (VPS / Kubernetes) | `.github/workflows/ci.yml`, `k8s/` |
| 4. Додатково | **a)** healthcheck + `autoheal` через `docker-socket-proxy`, **b)** `Makefile` + кросплатформний `scripts/task.py`, **c)** Prometheus (30d) + Alertmanager (webhook/Slack/Telegram) + Grafana + Loki + Promtail | розділ «Завдання 4» |

---

## Швидкий старт

**Потрібно:** Docker з Compose v2.17+ (Docker Desktop на Windows/macOS). На Windows без `make`, Git Bash чи WSL усі команди працюють через стандартний Python 3 (`python scripts/task.py ...`).

### 1. Завантажити проєкт

```bash
git clone --depth 1 https://github.com/NikitaHryshchenko/devops-task.git
cd devops-task
```

### 2. Налаштувати секрети і запустити

**Варіант А — через `.env` (швидкий локальний старт):**
```bash
cp .env.example .env                    # ОБОВ'ЯЗКОВО; потім змініть паролі в .env
docker compose up -d --build --wait     # або: make up / python scripts/task.py up
```

**Варіант Б — через Docker Secrets (рекомендовано для продакшену):**
```bash
cp .env.example .env
./scripts/init_secrets.sh               # або на Windows: python scripts/init_secrets.py
docker compose -f docker-compose.yml -f docker-compose.secrets.yml up -d --build --wait
```

Паролі можуть містити **будь-які спецсимволи** (`!@#%^&*:/?=+`) — підключення до PostgreSQL і `postgres-exporter` передають параметри окремо від URL-рядка та коректно екрануються в SQLAlchemy/Alembic.

| Адреса | Що там |
|---|---|
| http://localhost:8080 | додаток (кожен запит збільшує лічильник у PostgreSQL) |
| https://localhost:8443 | той самий додаток по HTTPS (самопідписаний локально або Let's Encrypt на домені) |
| http://localhost:8080/health | стан додатку і зв'язку з БД |
| http://localhost:9090 | Prometheus, зберігання 30 днів / 2 ГБ (лише з профілем `monitoring`) |
| http://localhost:9093 | Alertmanager з активним webhook receiver-ом (лише з профілем `monitoring`) |
| http://localhost:3000 | Grafana: дашборди метрик і централізованих логів Loki (лише з профілем `monitoring`) |

---

## Структура репозиторію

```
.
├── .github/workflows/ci.yml        # CI/CD пайплайн: lint -> test -> build/scan/test/push -> deploy
├── app/
│   ├── app.py                      # Flask: /, /health, /metrics
│   ├── db_config.py                # безпечне читання секретів (*_FILE) і параметрів БД
│   ├── migrate.py                  # обгортка над Alembic із advisory lock та CLI (upgrade/downgrade)
│   ├── alembic.ini                 # конфігурація Alembic
│   ├── alembic/versions/           # ревізії міграцій з upgrade() та downgrade()
│   └── requirements.txt
├── k8s/                            # маніфести Kubernetes (StatefulSet, Deployment + probes, Ingress + TLS)
├── monitoring/
│   ├── prometheus/                 # prometheus.yml, alerts.yml, alerts_test.yml
│   ├── alertmanager/               # alertmanager.yml + entrypoint.sh (Webhook / Slack / Telegram)
│   ├── alert-webhook/server.py     # вбудований HTTP-приймач алертів (/alerts, /health)
│   ├── loki/loki-config.yml        # конфігурація Loki (зберігання логів 30 днів)
│   ├── promtail/promtail-config.yml# збір логів контейнерів через docker-proxy у Loki
│   └── grafana/                    # provisioning (Prometheus + Loki) і дашборди (метрики + логи)
├── nginx/
│   ├── nginx.conf                  # сервери HTTP (80) і HTTPS (443)
│   ├── locations.inc               # спільні location-и, заголовки безпеки та ACME challenge
│   ├── 10-self-signed-cert.sh      # застосовує Let's Encrypt або генерує самопідписаний сертифікат
│   └── 20-letsencrypt-sync.sh      # підхоплює оновлений сертифікат і робить nginx reload
├── scripts/
│   ├── archive_logs.sh / .py       # архівування старих .log (Bash та кросплатформний Python)
│   ├── backup_db.sh / .py          # бекап PostgreSQL + SHA-256 + вивантаження в S3/SSH + ротація
│   ├── restore_db.sh / .py         # відновлення з перевіркою SHA-256
│   ├── verify_backup.sh / .py      # ізольована перевірка відновлення в тимчасовому контейнері
│   ├── init_secrets.sh / .py       # генерація файлів Docker Secrets у ./secrets/
│   ├── issue_cert.sh / .py         # отримання TLS-сертифіката Let's Encrypt через Certbot
│   ├── autoheal.sh                 # автоперезапуск unhealthy-контейнерів через docker-proxy
│   └── task.py                     # кросплатформна заміна Makefile (Windows / Linux / macOS)
├── tests/                          # pytest: unit, Alembic upgrade/downgrade, PostgreSQL integration, archive_logs.py
├── Dockerfile                      # builder -> test -> runtime (оновлені пакети), non-root, HEALTHCHECK
├── docker-compose.yml              # основний стек + docker-proxy + профілі monitoring і letsencrypt
├── docker-compose.secrets.yml      # overlay для Docker Secrets (*_FILE)
├── Makefile                        # команди для Linux/macOS (або Windows із make)
└── README.md
```

### Як влаштовано

```
браузер ─:8080/:8443─> nginx ──> web (gunicorn, Flask) ──> db (PostgreSQL)
  │                      ▲                                      ▲
  └─/.well-known─> certbot                                      │
                                                                │
prometheus (:9090, 30d) ─> web, postgres-exporter ──────────────┘
  │
  └──> alertmanager (:9093) ──> alert-webhook / Slack / Telegram

promtail ──(docker-proxy)──> loki (:3100, 30d) <── grafana (:3000)

autoheal ──(ізольована мережа socket-proxy)──> docker-proxy ──(ro, лише containers+restart)──> Docker API
```

---

## Команди (Linux/macOS та Windows)

На Windows без встановленого `make` використовуйте `python scripts/task.py <команда>` замість `make <команда>`:

| Make | Кросплатформно (`task.py`) | Що робить |
|---|---|---|
| `make up` | `python scripts/task.py up` | запустити стек і дочекатися healthy |
| `make monitoring` | `python scripts/task.py monitoring` | стек + Prometheus, Alertmanager, Grafana, Loki, Promtail |
| `make down` | `python scripts/task.py down` | зупинити (дані зберігаються) |
| `make smoke` | `python scripts/task.py smoke` | перевірка HTTP/HTTPS `/health` і `/` |
| `make test` | `python scripts/task.py test` | `ruff` + `pytest` у Docker-образі |
| `make lint` | `python scripts/task.py lint` | `shellcheck`, `hadolint`, `promtool`, `amtool`, `compose config` |
| `make backup` | `python scripts/task.py backup` | бекап БД + `.sha256` (+ S3/SSH за налаштування) |
| `make verify-backup` | `python scripts/task.py verify-backup` | тестове відновлення бекапу в тимчасовий контейнер PostgreSQL |
| `make restore f=<файл>` | `python scripts/task.py restore <файл>` | відновити БД з бекапу |
| `make init-secrets` | `python scripts/task.py init-secrets` | згенерувати файли секретів у `./secrets/` |
| `make migrate-up` | `python scripts/task.py migrate-up` | застосувати міграції Alembic вперед |
| `make migrate-down` | `python scripts/task.py migrate-down` | відкотити останню міграцію Alembic (`-1`) |
| `make cert` | `python scripts/issue_cert.py` | отримати сертифікат Let's Encrypt для `TLS_DOMAIN` |
| — | `python scripts/task.py archive-logs <dir>` | кросплатформно архівувати `.log` старші за 7 днів |

---

## Продакшен-можливості

### 1. Автоматичний деплой (CD) і Kubernetes
Job `deploy` у `.github/workflows/ci.yml` запускається після успішної збірки та публікації образу в GHCR:
* **VPS (Docker Compose через SSH):** задайте у GitHub Environment `production` секрети `DEPLOY_HOST`, `DEPLOY_SSH_KEY` (та опційно `DEPLOY_USER`, `DEPLOY_PORT`, `DEPLOY_PATH`, змінну `PUBLIC_HEALTH_URL`). Пайплайн синхронізує конфіги, завантажує точний щойно зібраний образ і робить `docker compose up -d --remove-orphans --wait`.
* **Kubernetes:** задайте секрет `KUBE_CONFIG` — пайплайн застосує `k8s/` (із `livenessProbe` та `readinessProbe`, без `autoheal` і Docker socket), оновить образ і дочекається `kubectl rollout status`.

### 2. Справжній TLS-сертифікат (Let's Encrypt / Certbot)
1. Вкажіть у `.env` реальний домен `TLS_DOMAIN=app.example.com` та `CERTBOT_EMAIL=admin@example.com`.
2. Запустіть стек із профілем автооновлення: `docker compose --profile letsencrypt up -d --wait`.
3. Отримайте перший сертифікат: `make cert` (або `python scripts/issue_cert.py`). Nginx автоматично переключиться на сертифікат Let's Encrypt і підхоплюватиме оновлення через `20-letsencrypt-sync.sh`.

### 3. Ізольований `autoheal` і Docker Secrets
* `autoheal` та `promtail` не мають доступу до `/var/run/docker.sock`. Вони працюють через `docker-proxy` (`tecnativa/docker-socket-proxy`) в ізольованій внутрішній мережі `socket-proxy`, де відкрито лише читання контейнерів і `restart`, а `EXEC`, `VOLUMES`, `IMAGES`, `SECRETS`, `BUILD` повністю заблоковані.
* Для продакшену використовуйте `docker-compose.secrets.yml` (`POSTGRES_PASSWORD_FILE`, `GF_SECURITY_ADMIN_PASSWORD__FILE`, `DATA_SOURCE_PASS_FILE`), щоб паролі не потрапляли у змінні оточення контейнерів.

### 4. Зовнішні бекапи та перевірка відновлення
* `scripts/backup_db.sh` та `scripts/backup_db.py` створюють SHA-256 контрольну суму та за наявності `BACKUP_S3_BUCKET` (або `BACKUP_REMOTE_DEST` для SSH) копіюють бекапи у зовнішнє сховище.
* `scripts/verify_backup.sh` / `scripts/verify_backup.py` піднімають тимчасовий контейнер `postgres:16-alpine`, відновлюють туди бекап, перевіряють таблиці й ревізію Alembic та видаляють тимчасовий контейнер. Ця перевірка також виконується в CI.

### 5. Моніторинг, централізовані логи та сповіщення
* **Prometheus** зберігає метрики `30d` (до `2GB`).
* **Alertmanager** має активні маршрути (`default-webhook`, `critical-webhook`) на внутрішній `alert-webhook` (`:9094/alerts`) та підтримує миттєве підключення `ALERT_WEBHOOK_URL`, `SLACK_WEBHOOK_URL` або `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` через `.env`.
* **Loki + Promtail** централізують логи всіх контейнерів і відображаються у Grafana на дашборді **«DevOps task — Centralized Logs (Loki)»**.

### 6. Міграції Alembic з відкатом
Міграції описані в `app/alembic/versions/` методами `upgrade()` і `downgrade()`. `app/migrate.py` захищає запуск PostgreSQL advisory lock-ом і автоматично переносить існуючі БД зі старої таблиці `schema_migrations` на `alembic_version`.

### 7. Блокуюче Trivy-сканування
У `Dockerfile` на етапі `runtime` оновлюються системні пакети безпеки, а в `.github/workflows/ci.yml` Trivy налаштований із `exit-code: "1"` для вразливостей `HIGH,CRITICAL` із доступними виправленнями.
