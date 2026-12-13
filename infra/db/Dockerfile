FROM postgres:16

ENV PYTHONPATH=/app
RUN apt-get update && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*
COPY services/observability.py /app/services/observability.py
COPY infra/logging/stream.py /app/infra/logging/stream.py

ENTRYPOINT ["python3", "/app/infra/logging/stream.py", "postgres", "docker-entrypoint.sh"]
CMD ["postgres"]
