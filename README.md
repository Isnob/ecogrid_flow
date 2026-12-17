<p align="center">
  <img src="docs/assets/hero-banner.svg" alt="EcoGrid Flow — On-Premise Compute Cost & Carbon Optimizer" width="100%" />
</p>

<p align="center">
  <a href="docs/ARCHITECTURE.md"><strong>Архитектура</strong></a> &nbsp;·&nbsp;
  <a href="docs/REQUIREMENTS.md"><strong>Требования</strong></a> &nbsp;·&nbsp;
  <a href="docs/contracts/README.md"><strong>Контракты API и ядра</strong></a> &nbsp;·&nbsp;
  <a href="docs/data/ERD.md"><strong>Данные и ERD</strong></a> &nbsp;·&nbsp;
  <a href="docs/adr/README.md"><strong>ADR</strong></a> &nbsp;·&nbsp;
  <a href="docs/research/pue.md"><strong>Исследования</strong></a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md"><strong>Процессы</strong></a>
</p>

<br />

**EcoGrid Flow** — On-Premise B2B-сервис, который подбирает для ресурсоёмких вычислений (обучение моделей, Spark/dbt-пайплайны, рендеринг, бэкапы) дата-центр и окно запуска, при которых электроэнергия обходится дешевле всего, а задача гарантированно успевает к дедлайну.

В расчёте объединяются два физических фактора: **биржевые цены на сутки вперёд (ENTSO-E Day-Ahead)** и **динамические затраты на охлаждение ЦОД (PUE)** по почасовому прогнозу погоды **Open-Meteo**. Сервис разворачивается целиком внутри контура клиента — во внешнюю сеть уходят только запросы загрузчиков котировок и погоды (`0 байт` корпоративных метаданных).

> [!NOTE]
> Проект разрабатывается командой **«Шпингалеты»** в рамках сквозной проектной работы по дисциплине **«Программная инженерия»** (профиль «Инженерия данных», 3 курс).

<br />

## Как работает оптимизация

<p align="center">
  <img src="docs/assets/pue-economics.svg" alt="Модель динамического PUE и почасовой арбитраж цен" width="100%" />
</p>

1. **Динамический PUE по погоде (`FR-ENG-01`).** При температуре до `+10 °C` площадка работает в режиме *Free Cooling* (`PUE = base_pue`); выше `+10 °C` включается *Chiller Cooling* с линейным ростом `+0.008` на каждый градус. Если прогноз погоды временно недоступен, ядро безопасно использует `base_pue`.
2. **Непрерывное скользящее окно (`FR-ENG-02..03`).** Задача неделима — алгоритм за линейное время $O(M)$ находит минимальную по стоимости непрерывную последовательность часов строго до `deadline` и сравнивает её с базовым расписанием клиента (`baseline_start` в `preferred_datacenter_id`).
3. **Защита от пропусков и сбоев (`ADR-001`, `ADR-003`).** Основная рекомендация (`is_fallback = false`) строится исключительно по реальным биржевым ценам. Если горизонт задачи выходит за опубликованные котировки, сервис дополнительно отдаёт оценочный вариант по 21-дневной медиане (`is_fallback = true`).

<br />

## Архитектура и изоляция контура

<p align="center">
  <img src="docs/assets/architecture-flow.svg" alt="Архитектура и потоки данных EcoGrid Flow" width="100%" />
</p>

Подробный разбор компонентов, транзакционных границ, контрактов **K1–K4** и состояния сервисов — в [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

<br />

## Границы MVP — Release 0.5 (декабрь 2026)

| Входит в Release 0.5 (MVP) | Вынесено в Release 1.0 (2-й семестр) |
| :--- | :--- |
| Автоматический сбор цен Day-Ahead (ENTSO-E) и прогноза погоды (Open-Meteo) для энергозон `DE-LU`, `FI`, `SE3` | Собственная ML-модель прогноза биржевых цен на 3–7 дней вперёд |
| Python Data Quality Gate (`etl_dq_log`, восстановление разрывов ≤ 1 ч через `boundary_mean`) | Автоматический запуск и остановка вычислительных инстансов через Cloud API / IPMI |
| Модель динамического PUE и поиск самого дешёвого непрерывного окна + гео-арбитраж | Готовый провайдер (Sensor / Operator) для Apache Airflow |
| REST API на FastAPI (`POST /api/v1/recommendations`, `/health`, Bearer Auth, Swagger UI) | Расширенная FinOps/Carbon аналитика и прод-SLA 99.9% |
| Веб-портал на Nginx с интерактивным симулятором экономии | — |

<br />

## Локальный запуск

В стеке Docker Compose работают пять сервисов: `web` (Nginx), `api` (FastAPI), `postgres` (PostgreSQL 16), `etl-worker` и шлюз фильтрации исходящего трафика `egress` ([ADR-004](docs/adr/ADR-004-compose-egress.md)). Воркер обновляет прогноз погоды каждые 3 часа и подтягивает цены ENTSO-E после ежедневной публикации около 13:00 CET.

### 1. Конфигурация и старт стека

```shell
# Создать локальный .env (задать API_TOKEN, ENTSOE_API_TOKEN и при необходимости пароль БД)
cp .env.example .env

# Поднять все сервисы и проверить готовность
docker compose up -d
docker compose ps
```

> [!TIP]
> После обновления кода пересобери образы командой `docker compose up -d --build`.

| Точка входа | Адрес по умолчанию | Назначение |
| :--- | :--- | :--- |
| **Веб-калькулятор** | [`http://localhost:8080/`](http://localhost:8080/) | Интерактивный симулятор задач (использует мок; управляется `WEB_PORT` и `WEB_BIND_ADDRESS`) |
| **Swagger UI** | [`http://localhost:8080/docs`](http://localhost:8080/docs) | Интерактивная спецификация REST API — нажми **Authorize** и введи `API_TOKEN` |
| **Healthcheck** | [`http://localhost:8080/health`](http://localhost:8080/health) | Проверка готовности API и подключения к PostgreSQL |
| **REST API** | `http://localhost:8080/api/` | Проксируется через Nginx; для внешнего origin настрой `API_CORS_ORIGINS` |

По умолчанию опубликованные порты привязаны к loopback (`API_PORT` и `POSTGRES_PORT` доступны локально).

### 2. Проверка БД и первичная загрузка данных

```shell
# Проверить сид справочника ЦОД
docker compose exec postgres psql -U ecogrid -d ecogrid -c "SELECT datacenter_id FROM datacenters;"

# Разово загрузить архив погоды по всем активным ЦОД
docker compose run --rm etl-worker python run_historical_weather.py --start-date 2023-10-01 --end-date 2026-10-20

# Загрузить 21-дневный архив цен для fallback (плюс сегодня и завтра)
docker compose run --rm etl-worker python run_prices.py --last-days 21
```

<details>
<summary><strong>Дополнительные команды обслуживания (произвольный архив, повторная миграция, логи, остановка)</strong></summary>

<br />

**Выгрузка произвольного исторического интервала цен (включительно):**
```shell
docker compose run --rm etl-worker python run_prices.py --start-date 2023-10-01 --end-date 2026-10-28
```

**Повторное применение схемы БД** (`infra/db/init.sql` выполняется автоматически только на пустой базе, но сам скрипт идемпотентный):
```shell
docker compose exec -T postgres psql -U ecogrid -d ecogrid < infra/db/init.sql
```

**Просмотр структурированных логов в JSON Lines:**
```shell
docker compose logs --no-log-prefix
```

**Остановка стека с сохранением данных:**
```shell
docker compose down
```

</details>

На каждый Pull Request в `develop` [CI-пайплайн](.github/workflows/ci.yml) автоматически запускает `ruff` и `pytest`, включая интеграционные тесты DQ Gate с PostgreSQL.

<br />

## Карта документации

| Раздел | Назначение |
| :--- | :--- |
| [**docs/ARCHITECTURE.md**](docs/ARCHITECTURE.md) | **С чего начать:** компоненты, поток данных, владельцы, контракты, состояние |
| [**docs/REQUIREMENTS.md**](docs/REQUIREMENTS.md) | Спецификация требований: FR, NFR, DR, ASR, ограничения и матрица MoSCoW |
| [**docs/contracts/**](docs/contracts/README.md) | Контракты расчётного ядра ([K3](docs/contracts/engine.md)) и REST API ([K4](docs/contracts/api.md)) |
| [**docs/data/**](docs/data/ERD.md) | Схема БД ([ERD](docs/data/ERD.md)), [каталог источников](docs/data/sources.md) и [S2T-маппинги](docs/data/s2t/) |
| [**docs/adr/**](docs/adr/README.md) | Архитектурные решения (ADR-001 — ADR-004) |
| [**docs/research/**](docs/research/pue.md) | Исследования: [модель PUE](docs/research/pue.md) и [анализ рынка](docs/research/market.md) |
| [**CONTRIBUTING.md**](CONTRIBUTING.md) | Правила работы команды: задачи, ветки, PR, ревью и Definition of Done |
| [`docs/status/`](docs/status/) · [`docs/archive/`](docs/archive/) | Внутренние статусы и учебные материалы (семинары, ТКУ1 — не источник истины) |

<br />

## Команда «Шпингалеты»

| Участник | Роль | Зона ответственности |
| :--- | :--- | :--- |
| **Богдан Леонов** | Team Lead / PO / Data Engineer | Бэклог, архитектура данных, схема БД, ETL и DQ Gate |
| **Александр Зейферт** | Lead Backend / DevOps | REST API на FastAPI, Docker Compose, Egress и CI |
| **Арина Антонова** | Data Analyst / ML Engineer | Модель динамического PUE, оптимизатор, EDA |
| **Максим Томов** | Frontend Developer | Веб-портал, интерактивный симулятор задач |
| **Григорий Витрик** | QA Engineer | Автотесты, фикстуры, проверки качества данных |
