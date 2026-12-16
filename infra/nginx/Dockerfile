FROM nginx:stable-alpine AS base

ENV PYTHONPATH=/app
RUN apk add --no-cache ca-certificates python3
COPY services/observability.py /app/services/observability.py
COPY infra/logging/stream.py /app/infra/logging/stream.py

FROM base AS egress
ENTRYPOINT ["python3", "/app/infra/logging/stream.py", "egress", "/docker-entrypoint.sh"]
CMD ["nginx", "-g", "daemon off;"]

FROM base AS web
RUN apk add --no-cache iptables setpriv \
    && printf '\nstream { include /etc/nginx/stream.conf; }\n' >> /etc/nginx/nginx.conf
COPY --chmod=755 infra/nginx/start-web.sh /usr/local/bin/start-web
COPY web/index.html web/style.css web/api-client.js web/script.js /usr/share/nginx/html/
ENTRYPOINT ["python3", "/app/infra/logging/stream.py", "web", "/usr/local/bin/start-web"]
CMD ["nginx", "-g", "daemon off;"]
