FROM python:3.11-slim

# Отключаем буферизацию вывода Python (чтобы логи сразу появлялись в docker compose logs)
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app

WORKDIR /app/services/etl

# Устанавливаем зависимости
COPY services/etl/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем исходный код
COPY services/etl/ .
COPY services/observability.py /app/services/observability.py
COPY infra/logging/stream.py /app/infra/logging/stream.py

ENTRYPOINT ["python", "/app/infra/logging/stream.py", "etl-worker"]
CMD ["python", "scheduler.py"]
