FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app
COPY services/api/requirements.txt ./services/api/requirements.txt
RUN pip install --no-cache-dir -r services/api/requirements.txt
COPY services/api/ ./services/api/
COPY services/engine/ ./services/engine/
COPY services/observability.py ./services/observability.py
COPY infra/logging/stream.py ./infra/logging/stream.py

EXPOSE 8000
ENTRYPOINT ["python", "/app/infra/logging/stream.py", "api"]
CMD ["python", "-m", "services.api.server"]
