# Makefile — короткі команди для роботи з проєктом.
# Потрібні: Docker з Compose v2 (2.17+), make. Запуск без аргументів — довідка.
# На Windows без make можна використовувати: python scripts/task.py <команда>
# Перед першим запуском: cp .env.example .env  (і змініть паролі).

COMPOSE    := docker compose
MONITORING := $(COMPOSE) --profile monitoring
IMAGE      := devops-task-web:local

# Параметри: make logs s=web      make restore f=backups/db_....sql.gz
s ?=
f ?=

.DEFAULT_GOAL := help
.PHONY: help build up down restart ps logs shell smoke test lint backup restore verify-backup init-secrets cert migrate-up migrate-down clean

help:
	@echo "Команди:"
	@echo "  make build         - зібрати образ додатку"
	@echo "  make up            - запустити основний стек (http://localhost:8080, https://localhost:8443)"
	@echo "  make monitoring    - те саме + Prometheus (:9090), Alertmanager (:9093), Grafana (:3000), Loki"
	@echo "  make down          - зупинити всі контейнери (дані БД зберігаються)"
	@echo "  make restart       - перезапустити стек"
	@echo "  make ps            - статуси контейнерів і healthcheck"
	@echo "  make logs          - логи всіх сервісів (make logs s=web - одного)"
	@echo "  make shell         - shell у контейнері (за замовчуванням web)"
	@echo "  make smoke         - швидка перевірка запущеного стеку"
	@echo "  make test          - ruff + pytest в Docker-образі (без запущеного стеку)"
	@echo "  make lint          - shellcheck + hadolint + promtool + amtool + перевірка compose"
	@echo "  make backup        - резервна копія БД у ./backups (+ SHA-256 і опційно S3/SSH)"
	@echo "  make restore f=<ф> - відновити БД з бекапу"
	@echo "  make verify-backup - перевірити відновлення останнього бекапу в ізольованому контейнері"
	@echo "  make init-secrets  - згенерувати файли Docker Secrets у ./secrets/"
	@echo "  make cert          - отримати TLS-сертифікат Let's Encrypt для TLS_DOMAIN"
	@echo "  make migrate-up    - застосувати міграції Alembic вперед"
	@echo "  make migrate-down  - відкотити останню міграцію Alembic (-1)"
	@echo "  make clean         - зупинити і видалити контейнери, volumes, образ"

build:
	$(COMPOSE) build

up:
	$(COMPOSE) up -d --build --wait

monitoring:
	$(MONITORING) up -d --build --wait

down:
	$(MONITORING) down

restart: down up

ps:
	$(MONITORING) ps

logs:
	$(MONITORING) logs -f --tail=100 $(s)

shell:
	$(COMPOSE) exec $(or $(s),web) sh

smoke:
	curl -fsS http://localhost:8080/health
	curl -fsS http://localhost:8080/
	curl -fsSk https://localhost:8443/health

test:
	docker build --target test --progress=plain .

lint:
	docker run --rm -v "$(CURDIR):/mnt" -w /mnt koalaman/shellcheck:v0.10.0 scripts/*.sh nginx/*.sh monitoring/alertmanager/entrypoint.sh
	docker run --rm -i hadolint/hadolint:v2.12.0 < Dockerfile
	docker run --rm -v "$(CURDIR)/monitoring/prometheus:/etc/prometheus:ro" --entrypoint promtool prom/prometheus:v3.1.0 check config /etc/prometheus/prometheus.yml
	docker run --rm -v "$(CURDIR)/monitoring/prometheus:/etc/prometheus:ro" --entrypoint promtool prom/prometheus:v3.1.0 test rules /etc/prometheus/alerts_test.yml
	docker run --rm -v "$(CURDIR)/monitoring/alertmanager:/cfg:ro" --entrypoint amtool prom/alertmanager:v0.28.0 check-config /cfg/alertmanager.yml
	$(MONITORING) config --quiet

backup:
	bash scripts/backup_db.sh ./backups

restore:
	bash scripts/restore_db.sh $(f)

verify-backup:
	bash scripts/verify_backup.sh $(f)

init-secrets:
	bash scripts/init_secrets.sh

cert:
	bash scripts/issue_cert.sh

migrate-up:
	$(COMPOSE) exec -T web python migrate.py upgrade

migrate-down:
	$(COMPOSE) exec -T web python migrate.py downgrade -1

clean:
	$(MONITORING) down -v --remove-orphans
	-docker image rm $(IMAGE)
