# Семинар 11. Эксплуатация и сопровождение

**Дата:** 15.12.2026  
**Статус:** Оформлено на базе фактической конфигурации [Docker Compose](../../../../docker-compose.yml), [`services/observability.py`](../../../../services/observability.py) и [README.md](../../../../README.md)  
**Владелец инфраструктуры:** Александр Зейферт (Lead Backend / DevOps)

---

## 1. Целевые показатели обслуживания

Целевые эксплуатационные метрики зафиксированы в [docs/REQUIREMENTS.md](../../../REQUIREMENTS.md#22-надежность-и-доступность-reliability--availability):

| Показатель | Требование | Целевое значение | Фактическое состояние (15.12.2026) |
| :--- | :--- | :--- | :--- |
| **Время восстановления (RTO)** | [`NFR-REL-02`](../../../REQUIREMENTS.md#22-надежность-и-доступность-reliability--availability) | $\le 30$ с (перезапуск контейнера `unless-stopped` + `/health`) | Настроено в [`docker-compose.yml`](../../../../docker-compose.yml) (`interval: 5s`, `restart: unless-stopped`) |
| **Деградация при сбое внешних API** | [`NFR-REL-03`](../../../REQUIREMENTS.md#22-надежность-и-доступность-reliability--availability) | 100% ответов в режиме Fallback, погрешность оценки $\le 15\%$ | Реализовано в [ядре K3](../../../../services/engine/engine.py) (медиана за 3 недели, `is_fallback = true`, [ADR-001](../../../adr/ADR-001-engine-input-data.md#2-горизонт-расчета-fallback-и-формат-результата)) |
| **Структурированное логирование** | [`NFR-MAINT-03`](../../../REQUIREMENTS.md#24-сопровождаемость-и-переносимость-maintainability--portability) | 100% логов в `stdout` в формате JSON Lines (JSONL) | Реализовано в [`services/observability.py`](../../../../services/observability.py) и [`infra/logging/stream.py`](../../../../infra/logging/stream.py) |
| **Доступность 24/7/365 (Uptime)** | [`NFR-REL-01`](../../../REQUIREMENTS.md#22-надежность-и-доступность-reliability--availability) | $\ge 99.9\%$ ($\le 43$ мин простоя/мес) | Перенесено во 2-й семестр (Release 1.0) |

---

## 2. Конфигурация и секреты

Конфигурация передаётся через файл `.env` (исключён из Git, шаблон — [`.env.example`](../../../../.env.example)):

| Переменная | Назначение | Значение по умолчанию / источник |
| :--- | :--- | :--- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Доступ к PostgreSQL 16 | `ecogrid`, `ecogrid_dev_password`, `ecogrid` |
| `API_TOKEN` | Статический Bearer-токен для `POST /api/v1/recommendations` | Задаётся в `.env` |
| `ENTSOE_API_TOKEN` | Security Token для API ENTSO-E | Задаётся в `.env` (без токена запрос не отправляется) |
| `WEATHER_UPDATE_INTERVAL_HOURS` | Период обновления прогноза Open-Meteo | `3` часа |
| `WEB_BIND_ADDRESS`, `WEB_PORT`, `API_PORT`, `POSTGRES_PORT` | Локальная привязка портов на loopback | `127.0.0.1`, `8080`, `8000`, `5432` |
| `API_CORS_ORIGINS` | Разрешённые origin для CORS | `http://localhost:5173,http://127.0.0.1:5173` |

---

## 3. Наблюдаемость и проверки готовности (Healthchecks)

1. **JSON Lines логирование ([`services/observability.py`](../../../../services/observability.py), [`infra/logging/stream.py`](../../../../infra/logging/stream.py)):**
   - Каждый лог содержит поля `timestamp` (ISO 8601 UTC), `level` (`INFO`/`WARNING`/`ERROR`), `trace_id`, `component`, `execution_time_ms` и `message`.
   - Секреты (`securityToken=...`, `Bearer ...`) автоматически маскируются регулярным выражением `_secrets` на `[redacted]`.
   - Nginx-логи (`web` и `egress`, [`web.conf`](../../../../infra/nginx/web.conf), [`egress.conf`](../../../../infra/nginx/egress.conf)) передают `$request_id` как `trace_id` для сквозной трассировки запроса.
2. **Healthchecks в [`docker-compose.yml`](../../../../docker-compose.yml):**
   - `postgres`: `pg_isready -U $POSTGRES_USER -d $POSTGRES_DB` (каждые 5 с).
   - `api`: HTTP GET `http://127.0.0.1:8000/health` (каждые 5 с).
   - `web`: `wget -q -O /dev/null http://127.0.0.1/health` (каждые 5 с).
   - `egress`: `wget -q -O /dev/null http://127.0.0.1:8080/health` (каждые 5 с).
3. **Журнал качества данных:** таблица [`etl_dq_log`](../../../data/ERD.md#происхождение-данных-и-журнал) в PostgreSQL ([init.sql](../../../../infra/db/init.sql)) фиксирует отбракованные записи и пропуски при работе ETL.

---

## 4. Инструкция запуска, сопровождения и восстановления

```shell
# 1. Подготовка конфигурации
cp .env.example .env

# 2. Запуск всего стека и проверка статуса
docker compose up -d
docker compose ps

# 3. Проверка БД и справочника ЦОД
docker compose exec postgres psql -U ecogrid -d ecogrid -c "SELECT datacenter_id FROM datacenters;"

# 4. Идемпотентное применение / обновление схемы БД без пересоздания volume
docker compose exec -T postgres psql -U ecogrid -d ecogrid < infra/db/init.sql

# 5. Разовая загрузка архива погоды и дозагрузка цен (ветка ID24_EGF-32)
docker compose run --rm etl-worker python run_historical_weather.py --start-date 2023-10-01 --end-date 2026-10-20
docker compose run --rm etl-worker python run_prices.py --last-days 21

# 6. Просмотр структурированных логов и остановка без потери данных
docker compose logs --no-log-prefix
docker compose down
```

Валидность конфигурации `docker-compose.yml` проверена локально `15.12.2026` командой `docker compose config --quiet` (код возврата `0`).
