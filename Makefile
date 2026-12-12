# Makefile — короткі команди для роботи з проєктом.
# Потрібні: Docker з Compose v2 (2.17+), make. Запуск без аргументів — довідка.
# Перед першим запуском: cp .env.example .env  (і змініть паролі).

COMPOSE    := docker compose
MONITORING := $(COMPOSE) --profile monitoring
IMAGE      := devops-task-web:local

# Параметри: make logs s=web      make restore f=backups/db_....sql.gz
s ?=
f ?=

.DEFAULT_GOAL := help
.PHONY: help build up down restart ps logs shell smoke test lint monitoring backup restore clean

help:
	@echo "Команди:"
	@echo "  make build       - зібрати образ додатку"
	@echo "  make up          - запустити web + db + nginx (http://localhost:8080, https://localhost:8443)"
	@echo "  make monitoring  - те саме + Prometheus (:9090), Alertmanager (:9093), Grafana (:3000)"
	@echo "  make down        - зупинити всі контейнери (дані БД зберігаються)"
	@echo "  make restart     - перезапустити стек"
	@echo "  make ps          - статуси контейнерів і healthcheck"
	@echo "  make logs        - логи всіх сервісів (make logs s=web - одного)"
	@echo "  make shell       - shell у контейнері (за замовчуванням web)"
	@echo "  make smoke       - швидка перевірка запущеного стеку"
	@echo "  make test        - ruff + pytest в Docker-образі (без запущеного стеку)"
	@echo "  make lint        - shellcheck + hadolint + перевірка compose і конфігів моніторингу"
	@echo "  make backup      - резервна копія БД у ./backups"
	@echo "  make restore f=<файл>  - відновити БД з бекапу"
	@echo "  make clean       - зупинити і видалити контейнери, volumes, образ"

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
	docker run --rm -v "$(CURDIR):/mnt" -w /mnt koalaman/shellcheck:v0.10.0 scripts/archive_logs.sh scripts/backup_db.sh scripts/restore_db.sh nginx/10-self-signed-cert.sh
	docker run --rm -i hadolint/hadolint:v2.12.0 < Dockerfile
	docker run --rm -v "$(CURDIR)/monitoring/prometheus:/etc/prometheus:ro" --entrypoint promtool prom/prometheus:v3.1.0 check config /etc/prometheus/prometheus.yml
	docker run --rm -v "$(CURDIR)/monitoring/prometheus:/etc/prometheus:ro" --entrypoint promtool prom/prometheus:v3.1.0 test rules /etc/prometheus/alerts_test.yml
	$(MONITORING) config --quiet

backup:
	bash scripts/backup_db.sh ./backups

restore:
	bash scripts/restore_db.sh $(f)

clean:
	$(MONITORING) down -v --remove-orphans
	-docker image rm $(IMAGE)
