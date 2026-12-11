# Makefile — короткі команди для роботи з проєктом.
# Потрібні: Docker з Compose v2 (2.17+), make. Запуск без аргументів — довідка.

COMPOSE    := docker compose
MONITORING := $(COMPOSE) --profile monitoring
IMAGE      := devops-task-web:local

# Сервіс для logs/shell: make logs s=web
s ?=

.DEFAULT_GOAL := help
.PHONY: help build up down restart ps logs shell test monitoring lint clean

help:
	@echo "Команди:"
	@echo "  make build       - зібрати образ додатку"
	@echo "  make up          - запустити web + db + nginx (http://localhost:8080)"
	@echo "  make monitoring  - те саме + Prometheus (:9090) і Grafana (:3000)"
	@echo "  make down        - зупинити всі контейнери (дані БД зберігаються)"
	@echo "  make restart     - перезапустити стек"
	@echo "  make ps          - статуси контейнерів і healthcheck"
	@echo "  make logs        - логи всіх сервісів (make logs s=web - одного)"
	@echo "  make shell       - shell у контейнері (за замовчуванням web)"
	@echo "  make test        - smoke-тест запущеного стеку"
	@echo "  make lint        - shellcheck + hadolint + перевірка compose"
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

test:
	curl -fsS http://localhost:8080/health
	curl -fsS http://localhost:8080/

lint:
	docker run --rm -v "$(CURDIR):/mnt" -w /mnt koalaman/shellcheck:v0.10.0 scripts/archive_logs.sh
	docker run --rm -i hadolint/hadolint:v2.12.0 < Dockerfile
	$(MONITORING) config --quiet

clean:
	$(MONITORING) down -v --remove-orphans
	-docker image rm $(IMAGE)
