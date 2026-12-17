# Семинар 14. Контейнеризация, поставка и безопасность ПО

**Дата:** 15.12.2026  
**Статус:** Реализовано в [`docker-compose.yml`](../../../../docker-compose.yml), `infra/` и [`docs/adr/ADR-004-compose-egress.md`](../../../adr/ADR-004-compose-egress.md)  
**Владелец:** Александр Зейферт (Lead Backend / DevOps)

---

## 1. Контейнеризация и сетевая топология

Стек описан в [`docker-compose.yml`](../../../../docker-compose.yml) и состоит из 5 контейнеров, изолированных по 6 Docker-сетям (`backend`, `frontend`, `database-access`, `etl-egress` — с флагом `internal: true`, а также `ingress` и `outbound`):

| Контейнер | Назначение | Подключённые сети | Публикация портов |
| :--- | :--- | :--- | :--- |
| `postgres` | PostgreSQL 16 + схема [`infra/db/init.sql`](../../../../infra/db/init.sql) | `backend`, `database-access` | Нет (проксируется через `web` на `127.0.0.1:5432`, [stream.conf](../../../../infra/nginx/stream.conf)) |
| `etl-worker` | Сбор цен ENTSO-E, погоды Open-Meteo, DQ Gate ([scheduler.py](../../../../services/etl/scheduler.py)) | `backend`, `etl-egress` | Нет |
| `api` | FastAPI + расчётное ядро K3 ([main.py](../../../../services/api/main.py), [engine.py](../../../../services/engine/engine.py)) | `backend`, `frontend` | Нет (проксируется через `web` на `127.0.0.1:8000`) |
| `web` | Nginx (статика веба [web/](../../../../web/index.html), прокси `/api/`, `/health`, TCP-стрим БД, [web.conf](../../../../infra/nginx/web.conf)) | `frontend`, `database-access`, `ingress` | `127.0.0.1:8080`, `8000`, `5432` |
| `egress` | Nginx-шлюз исходящего HTTPS-трафика для ETL ([egress.conf](../../../../infra/nginx/egress.conf)) | `etl-egress`, `outbound` | Нет |

```mermaid
flowchart TD
    User["Пользователь / Оркестратор"] --> Web["web Nginx (ingress)"]
    Web --> API["api FastAPI (frontend, backend)"]
    API --> DB["postgres 16 (backend)"]
    ETL["etl-worker (backend, etl-egress)"] --> DB
    ETL --> Egress["egress Nginx (etl-egress, outbound)"]
    Egress --> ENTSOE["web-api.tp.entsoe.eu:443"]
    Egress --> OM["api.open-meteo.com / archive-api.open-meteo.com:443"]
```

---

## 2. Меры безопасности ПО (ADR-004 и NFR-SEC-01..03)

1. **Фильтрация исходящего трафика ([`infra/nginx/egress.conf`](../../../../infra/nginx/egress.conf), [`ADR-004`](../../../adr/ADR-004-compose-egress.md#решение)):**
   - `egress` разрешает только `GET` на 3 фиксированных маршрутах: `/entsoe`, `/forecast`, `/archive` (порт 443 с проверкой TLS-сертификатов `proxy_ssl_verify on`).
   - Прочие маршруты отклоняются с `403`, редиректы поставщиков блокируются (`502`), заголовки и тело запроса клиента не пробрасываются (`proxy_pass_request_headers off`).
2. **Изоляция контейнеров ([`docker-compose.yml`](../../../../docker-compose.yml), [`infra/nginx/start-web.sh`](../../../../infra/nginx/start-web.sh), [ADR-004](../../../adr/ADR-004-compose-egress.md#решение)):**
   - Все 5 сервисов запускаются с `cap_drop: [NET_RAW]`; на `postgres`, `etl-worker`, `api`, `web` задан `dns: [127.0.0.1]`.
   - На `web` отключён IPv6, а `start-web.sh` добавляет правило `iptables` на запрет новых исходящих соединений с интерфейса входящего трафика, после чего сбрасывает привилегии (`setpriv --bounding-set=-net_admin --no-new-privs`).
3. **Авторизация и секреты:**
   - Эндпоинт `POST /api/v1/recommendations` ([main.py](../../../../services/api/main.py)) защищён Bearer-токеном (`API_TOKEN`).
   - Все секреты (`API_TOKEN`, `ENTSOE_API_TOKEN`, `POSTGRES_PASSWORD`) хранятся только в `.env` (шаблон [.env.example](../../../../.env.example), исключён в `.gitignore`) и маскируются в JSONL-логах ([observability.py](../../../../services/observability.py)).

---

## 3. Поставка и возврат к предыдущей версии (Rollback)

- **Поставка:** клонирование/обновление нужного коммита или тега, настройка `.env` из [`.env.example`](../../../../.env.example), запуск `docker compose up -d --build`.
- **Откат к предыдущей версии:**
  1. `git checkout <предыдущий_рабочий_коммит_или_тег>`
  2. `docker compose up -d --build`
  3. Данные в PostgreSQL сохраняются благодаря именованному тому `postgres_data` (при откате без разрушающих миграций; [`infra/db/init.sql`](../../../../infra/db/init.sql) идемпотентен).

**Фактическое состояние и ограничения на 15.12.2026:**
- Конфигурация `docker-compose.yml` проверена локально (`docker compose config --quiet`, код `0`).
- `ADR-004` имеет статус «Предложено» (ожидает финального утверждения).
- Автоматическая доставка (CD) и сканеры уязвимостей образов/зависимостей (`trivy`, `pip-audit`, `bandit`) в CI пока не настроены и переносятся на 2-й семестр.
