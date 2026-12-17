<p align="center">
  <img src="assets/banner-architecture.svg" alt="Архитектура EcoGrid Flow" width="100%" />
</p>

<p align="center">
  <a href="../README.md">Overview</a> &nbsp;·&nbsp;
  <strong>Архитектура</strong> &nbsp;·&nbsp;
  <a href="REQUIREMENTS.md">Требования</a> &nbsp;·&nbsp;
  <a href="contracts/README.md">Контракты</a> &nbsp;·&nbsp;
  <a href="data/ERD.md">Данные и ERD</a> &nbsp;·&nbsp;
  <a href="adr/README.md">ADR</a> &nbsp;·&nbsp;
  <a href="research/pue.md">Исследования</a> &nbsp;·&nbsp;
  <a href="../CONTRIBUTING.md">Процессы</a>
</p>

<br />

# Архитектура EcoGrid Flow

Документ описывает компоненты системы, потоки данных, межсервисные контракты и текущее состояние реализации.

**Что делает система.** По биржевым ценам на электроэнергию на сутки вперёд (ENTSO-E), прогнозу погоды (Open-Meteo) и справочнику ЦОД сервис подбирает для вычислительной задачи клиента дату, время запуска и площадку с минимальной итоговой стоимостью в пределах дедлайна. Контур разворачивается целиком **On-Premise**: во внешнюю сеть выходят только загрузчики данных через белый список FQDN.

<br />

## 1. Компоненты и поток данных

<p align="center">
  <img src="assets/architecture-flow.svg" alt="Топология и поток данных EcoGrid Flow" width="100%" />
</p>

<details>
<summary><strong>Показать текстовую Mermaid-схему потоков</strong></summary>

```mermaid
flowchart LR
    ENTSOE["ENTSO-E<br/>цены Day-Ahead"] --> Egress
    OM["Open-Meteo<br/>прогноз и архив погоды"] --> Egress
    Egress["Шлюз ETL"] --> ETL
    ETL["etl-worker<br/>сбор + DQ"] --> DB[("PostgreSQL 16")]
    Client["Оркестратор клиента<br/>(Airflow и т. п.)"] -->|POST /api/v1/recommendations| API
    Web["Nginx<br/>статика и прокси"] -->|/api/| API
    API["API<br/>FastAPI"] -->|SQL: цены, погода, ЦОД| DB
    API -->|ряды по ЦОД| Core["Расчетное ядро<br/>PUE + оптимизатор"]
    Core -->|рекомендация| API
    API -->|jobs, recommendations| DB
```

</details>

<br />

| Компонент | Что делает | Где в репозитории | Владелец | Состояние |
| :--- | :--- | :--- | :---: | :--- |
| **etl-worker** | Загружает погоду и цены, проверяет качество данных, пишет в БД | [`services/etl/`](../services/etl/scheduler.py) | Богдан | Почасовой прогноз погоды обновляется каждые 3 ч, архив — разовым запуском. Цены — после публикации около 13:00 CET с повтором каждые 15 мин, пока не появятся цены на завтра; архив — разовым запуском. DQ цен и прогноза реализован; архив погоды загружается без этого DQ-gate |
| **PostgreSQL** | Хранит цены, погоду, справочник ЦОД, задачи и рекомендации | [`infra/db/init.sql`](../infra/db/init.sql) | Богдан | 7 таблиц (включая `etl_dq_log`), представление полных почасовых цен с `is_estimated`, сид 3 ЦОД |
| **API** | Принимает запрос, собирает данные из БД, вызывает ядро, сохраняет и возвращает рекомендацию | [`services/api/main.py`](../services/api/main.py) | Александр | FastAPI с проверкой готовности `/health`, Bearer-авторизацией и Swagger UI |
| **Расчётное ядро** | Модель PUE и поиск самого дешёвого окна и ЦОД под дедлайн | [`services/engine/contracts.py`](../services/engine/contracts.py), [`engine.py`](../services/engine/engine.py) | Арина | API вызывает `recommend()` по K3 |
| **Веб-портал** | Форма задачи и график стоимости по часам | [`web/`](../web/index.html) | Максим | Nginx раздаёт статику и проксирует API. Форма использует мок ([`mock-api.js`](../web/mock-api.js)) |
| **Тесты и DQ** | Тестовые данные, автотесты, правила проверки данных | [`services/etl/tests/`](../services/etl/tests/test_dq_gate.py), [`run_prices.py`](../services/etl/run_prices.py), [`run_weather.py`](../services/etl/run_weather.py) | Григорий (тесты), Богдан (DQ) | Фикстуры, тесты сборщиков и DQ; проверки PostgreSQL включаются через `DQ_TEST_DSN` |
| **Инфраструктура** | Docker Compose, CI, фильтрация egress, JSONL | [`docker-compose.yml`](../docker-compose.yml), [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | Александр | Compose запускает веб, API, БД, ETL и шлюз. CI проверяет PR в `develop` |

<br />

## 2. Как должен проходить запрос рекомендации

1. **Клиент** отправляет параметры задачи в **API** (`POST /api/v1/recommendations`).
2. **API** валидирует запрос — некорректный отклоняется с `422` без записи в БД — и подготавливает задачу к сохранению.
3. **API** собирает из БД непрерывные почасовые ряды UTC по каждому допустимому ЦОД: цены, температуру и `base_pue`.
4. **Ядро** по этим рядам выбирает ЦОД и окно запуска, рассчитывает базовую стоимость и экономию.
5. **API** сохраняет задачу в `jobs` и результаты в `recommendations` одной транзакцией и возвращает ответ клиенту.

> [!TIP]
> Правила расчёта зафиксированы в [требованиях](REQUIREMENTS.md) (`FR-ENG-01…05`) и [ADR-001](adr/ADR-001-engine-input-data.md); формат HTTP-запроса, ответа и ошибок — в [контракте API (K4)](contracts/api.md).

<br />

## 3. Контракты между частями

Контракт — это договорённость о формате данных между поставщиком и потребителем. Пока контракт стабилен, команды разрабатывают сервисы независимо. Изменения вносятся только через PR с обязательным ревью потребителя (см. [CONTRIBUTING](../CONTRIBUTING.md)).

| Контракт | Между кем | Пишет | Ревьюит | Где лежит | Состояние |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **K1. Внешние источники** | ENTSO-E, Open-Meteo → etl-worker | Богдан | Григорий | [S2T-маппинги](data/s2t/S2T_open_meteo.md) | Сборщики Open-Meteo и ENTSO-E реализованы; для живой загрузки цен нужен токен |
| **K2. Схема БД** | etl-worker → БД → API | Богдан | Александр, Григорий | [`infra/db/init.sql`](../infra/db/init.sql), [ERD](data/ERD.md) | Готово (v1) |
| **K3. Вход и выход ядра** | API ↔ ядро | Арина | Александр | [контракт](contracts/engine.md), [`services/engine/contracts.py`](../services/engine/contracts.py) | Реализован |
| **K4. REST API** | API ↔ веб-портал, клиент | Александр | Максим, Григорий | [контракт](contracts/api.md), [`services/api/schemas.py`](../services/api/schemas.py) | Реализован `POST /api/v1/recommendations` |

<br />

## 4. Решения

| Решение | Документ | Статус |
| :--- | :--- | :--- |
| Время — UTC; ядро на почасовой сетке; основная рекомендация — по реальным ценам, плюс оценочный вариант до дедлайна; без прогноза погоды — `base_pue`; ряды собирает API, ядро не обращается к БД | [ADR-001](adr/ADR-001-engine-input-data.md) | Принято |
| Кто пишет и читает какие таблицы; что гарантирует ETL; задача и рекомендация пишутся одной транзакцией; схема меняется через PR с ревью потребителя | [ADR-002](adr/ADR-002-db-api-contract.md) | Принято |
| DQ цен и прогноза: диапазоны, журнал, восстановление внутренних пропусков до часа, маркировка оценочных цен | [ADR-003](adr/ADR-003-dq-gate.md) | Принято; реализация в `develop` |
| Фиксированные HTTPS-маршруты ETL и сетевое разделение контейнеров | [ADR-004](adr/ADR-004-compose-egress.md) | Предложено |
| Проверки диапазонов значений — в Python до записи, а не `CHECK` в БД | [ERD, п. 4](data/ERD.md) | Принято |
| Цены хранятся в исходном шаге (`PT60M` / `PT15M`), ключ включает `resolution` | [ERD, п. 3](data/ERD.md) | Принято |

Новое сквозное решение оформляется как ADR в [`docs/adr/`](adr/README.md) со статусом «Предложено» и переходит в «Принято» после PR с ревью затронутых сторон.

<br />

## 5. Окружение и запуск

- **Стек:** Python 3.11, PostgreSQL 16, Docker Compose; API — FastAPI; веб-портал — HTML / CSS / JavaScript.
- **Энергозоны MVP:** `DE-LU`, `FI`, `SE3` — по одному синтетическому ЦОД в каждой.
- **Сеть:** наружу через шлюз `egress` проходят только запросы ETL к ENTSO-E и Open-Meteo ([ADR-004](adr/ADR-004-compose-egress.md)).
- **Логи:** контейнеры выводят JSON Lines в `stdout`. Для запроса через Nginx HTTP-логи веба и API связаны по `trace_id`. В `execution_time_ms` указывается длительность запроса или работы ETL (для событий без измеряемой операции — `0`).
- **Секреты:** только через `.env` (в Git не попадает), шаблон — [`.env.example`](../.env.example).
- **Локальный запуск:** пошаговая инструкция в [README](../README.md#локальный-запуск).

<br />

## 6. Карта документации

| Документ | О чём |
| :--- | :--- |
| [REQUIREMENTS.md](REQUIREMENTS.md) | Требования: FR, NFR, DR, ASR, приоритеты |
| [adr/](adr/README.md) | Архитектурные решения (ADR-001 — ADR-004) |
| [data/ERD.md](data/ERD.md) | Схема БД: диаграмма, ключи, описание полей |
| [data/sources.md](data/sources.md) | Источники данных и правила загрузки |
| [data/s2t/](data/s2t/) | Маппинг полей источник → таблица |
| [contracts/](contracts/README.md) | Контракты ядра и API |
| [research/](research/pue.md) | Исследования: рынок, параметры модели PUE |
| [status/](status/) | Еженедельные статусы |
| [archive/](archive/) | Учебные материалы (семинары, ТКУ1) — не источник истины |
