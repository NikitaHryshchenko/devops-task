import os

# Має бути встановлено ДО імпорту app.py: у unit-тестах бази даних немає
os.environ.setdefault("SKIP_DB_INIT", "1")
