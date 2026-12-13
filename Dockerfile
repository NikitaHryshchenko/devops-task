# syntax=docker/dockerfile:1

############################
# Stage 1: builder — ставимо залежності у віртуальне оточення
############################
FROM python:3.13-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
# Спочатку лише requirements — кешування шару, поки залежності не змінились
COPY app/requirements.txt .
RUN pip install -r requirements.txt

############################
# Stage 2 (необов'язковий): test — лінтер і тести в тому ж оточенні, що й прод.
# Запуск: docker build --target test .   (або: make test)
############################
FROM builder AS test

WORKDIR /src
COPY requirements-dev.txt pyproject.toml ./
COPY app/ app/
COPY tests/ tests/
RUN pip install -r requirements-dev.txt \
    && ruff check . \
    && pytest -q

############################
# Stage 3: runtime — мінімальний фінальний образ
############################
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus_multiproc

# Оновлюємо системні пакети з виправленими CVE, щоб образ проходив Trivy-скан
# hadolint ignore=DL3005
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid 10001 --no-create-home app

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY app/ .

USER 10001:10001
EXPOSE 5000

HEALTHCHECK --interval=15s --timeout=3s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=2)"

# Налаштування (bind, workers, preload, метрики) — у gunicorn.conf.py
CMD ["gunicorn", "--config", "gunicorn.conf.py", "app:app"]
