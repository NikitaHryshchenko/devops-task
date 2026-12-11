"""Конфігурація gunicorn."""
import os
import shutil

bind = "0.0.0.0:5000"
workers = int(os.environ.get("GUNICORN_WORKERS", "2"))
preload_app = True          # init_db() виконується один раз, до fork воркерів
accesslog = "-"             # access-лог у stdout -> docker logs
errorlog = "-"

# Prometheus multiprocess: директорія з файлами метрик має бути порожньою на
# старті (у т.ч. після restart контейнера). Конфіг читається раніше, ніж
# імпортується додаток, тому чистимо тут.
_metrics_dir = os.environ.get("PROMETHEUS_MULTIPROC_DIR")
if _metrics_dir:
    shutil.rmtree(_metrics_dir, ignore_errors=True)
    os.makedirs(_metrics_dir, exist_ok=True)


def child_exit(server, worker):
    """Прибирає метрики завершеного воркера."""
    if _metrics_dir:
        from prometheus_client import multiprocess

        multiprocess.mark_process_dead(worker.pid)
