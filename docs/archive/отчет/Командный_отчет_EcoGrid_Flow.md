# ОТЧЕТ О ВЫПОЛНЕНИИ КОМАНДНОГО ПРОЕКТА

Дисциплина «Программная инженерия»  
Профиль «Инженерия данных», первый семестр

**Название проекта:** EcoGrid Flow  
**Учебная группа:** ИД24  
**Ссылка на пространство в «Сфера.Знания»:** https://fa.saas.sferaplatform.ru/knowledge/pages?id=679  
**Ссылка на проект в «Сфера.Задачи»:** https://fa.saas.sferaplatform.ru/tasks/area/ID24_EGF/view/332  
**Ссылка на репозиторий:** https://github.com/Isnob/ecogrid_flow

## Состав команды

| № | ФИО | Роль и зона ответственности |
| :---: | :--- | :--- |
| 1 | Леонов Богдан Павлович | Team Lead / Product Owner / Data Engineer — бэклог, архитектура данных, схема БД, ETL |
| 2 | Зейферт Александр Сергеевич | Lead Backend / DevOps — REST API на FastAPI, Docker Compose, egress-безопасность, CI |
| 3 | Томов Максим Сергеевич | Frontend Developer — веб-портал и интерактивный калькулятор экономии |
| 4 | Антонова Арина Владиславовна | Data Analyst / ML Engineer — модель динамического PUE, расчётное ядро оптимизации, EDA |
| 5 | Витрик Григорий Сергеевич | QA Engineer — стратегия тестирования, Data Quality Gate, автотесты и интеграционная приёмка |

---

## 1. Общая характеристика проекта

- **Проблема:** Запуск ресурсоёмких вычислительных задач (обучение ML-моделей, пересчёт DWH, Spark/dbt-пайплайны, рендеринг) в компаниях обычно выполняется по жёсткому расписанию в фиксированных дата-центрах без учёта волатильности оптовых цен на электроэнергию (отрицательные и минимальные цены в часы избытка ВИЭ против пиковых тарифов) и затрат на охлаждение ЦОД. Ручной поиск оптимального времени и локации запуска невозможен.
- **Цель:** Разработать On-Premise аналитический B2B-сервис **EcoGrid Flow**, который агрегирует биржевые цены Day-Ahead и метеоданные, рассчитывает динамический коэффициент энергоэффективности ЦОД (PUE) и автоматически подбирает самое дешёвое непрерывное временное окно и дата-центр (гео-арбитраж) до заданного дедлайна задачи.
- **Пользователи:** DataOps / Data Engineers (автоматический выбор окна запуска через API), MLOps-инженеры (планирование обучения моделей), FinOps / ESG-менеджеры (контроль экономии и снижение затрат).
- **Основные функции и границы проекта (MVP / Release 0.5):**
  - **Входит в первый семестр:** автоматический сбор цен Day-Ahead (ENTSO-E) и прогноза погоды (Open-Meteo) для энергозон `DE-LU`, `FI`, `SE3`; проверка качества данных (DQ Gate); модель динамического PUE и оптимизатор непрерывного скользящего окна (включая fallback по 3-недельной медиане); REST API `POST /api/v1/recommendations` с Bearer-авторизацией и Swagger UI; веб-калькулятор; контейнеризация в Docker Compose с `egress`-фильтрацией.
  - **Вынесено во второй семестр (Release 1.0):** собственная ML-модель прогноза цен на 3–7 дней, провайдер для Apache Airflow, автоматическое управление инстансами и аналитика выбросов $CO_2$.

---

## 2. Организация и управление разработкой

- **Порядок работы:** Kanban-подход с WIP-ограничением (не более одной задачи в работе на участника), двухнедельными контрольными точками (`M1`–`M5`), обязательным код-ревью и Definition of Done ([CONTRIBUTING.md](../../../CONTRIBUTING.md)).
- **Декомпозиция и этапы:** работы разбиты по 5 эпикам (`ID24_EGF-9` Web, `ID24_EGF-10` Backend, `ID24_EGF-11` Core engine, `ID24_EGF-12` Storage layer, `ID24_EGF-13` Ingestion & DQ), фичам и задачам спринта `release 0.5` (подробно — в [семинаре 5](https://fa.saas.sferaplatform.ru/knowledge/pages?id=1188)).
- **Контрольные точки:** утверждение паспорта и ролей (`M1`), спецификация требований и контрактов (`M2`), готовность БД, ETL и прототипа веба (`M3` / [ТКУ1](../tku1/README.md)), реализация ядра K3 и API K4 (`M4`), интеграция Compose/CI и подготовка к сдаче версии 0.5 (`M5`, декабрь 2026).
- **Распределение ответственности:** принцип «API/контракт раньше кода» — поставщик пишет контракт (K1–K4, [ARCHITECTURE](../../ARCHITECTURE.md#3-контракты-между-частями)), потребитель его ревьюит; сквозные решения фиксируются через ADR ([ADR-001](../../adr/ADR-001-engine-input-data.md), [ADR-002](../../adr/ADR-002-db-api-contract.md), [ADR-003](../../adr/ADR-003-dq-gate.md), [ADR-004](../../adr/ADR-004-compose-egress.md)).
- **Ключевые риски и меры реагирования:** задержка токена ENTSO-E или недоступность API (работа по сохранённым XML-фикстурам, режим fallback по 3-недельной медиане, [ADR-001](../../adr/ADR-001-engine-input-data.md#2-горизонт-расчета-fallback-и-формат-результата)), рассинхронизация интерфейсов (контракты K3/K4 в коде и [ADR-002](../../adr/ADR-002-db-api-contract.md)), утечка метаданных клиента наружу (сетевая изоляция через `egress`-шлюз, [ADR-004](../../adr/ADR-004-compose-egress.md#решение)). Реестр рисков — в [семинаре 6](https://fa.saas.sferaplatform.ru/knowledge/pages?id=1309).
- **Ссылки:** [доска «Сфера.Задачи»](https://fa.saas.sferaplatform.ru/tasks/area/ID24_EGF/view/332), [«Сфера.Знания»](https://fa.saas.sferaplatform.ru/knowledge/pages?id=679), [`CONTRIBUTING.md`](https://github.com/Isnob/ecogrid_flow/blob/develop/CONTRIBUTING.md).

---

## 3. Предметная область и требования

- **Модели процессов до и после внедрения:** до внедрения вычислительные пайплайны запускаются по статичному расписанию в одном ЦОД без учёта цен на электроэнергию и температуры охлаждения; после внедрения оркестратор или пользователь запрашивает `POST /api/v1/recommendations` ([main.py](../../../services/api/main.py)), получает оптимальный ЦОД и окно запуска до дедлайна с оценкой экономии относительно базового сценария (`baseline_cost_eur`). Подробные диаграммы и контекст — в [семинаре 3](https://fa.saas.sferaplatform.ru/knowledge/pages?id=969).
- **Источники данных ([sources.md](../../data/sources.md), [S2T_open_meteo](../../data/s2t/S2T_open_meteo.md), [S2T_jobs](../../data/s2t/S2T_jobs.md), [S2T_recommendations](../../data/s2t/S2T_recommendations.md)):**
  1. **[ENTSO-E Transparency Platform](../../../services/etl/collectors/entso_e_days_ahead.py)** — почасовые/15-минутные цены Day-Ahead (`PT60M` / `PT15M`, EUR/MWh) для зон `DE-LU`, `FI`, `SE3` (ежедневный опрос после 13:00 CET + исторический архив).
  2. **[Open-Meteo API](../../../services/etl/collectors/open_meteo.py)** — почасовой прогноз погоды на 16 дней (обновление каждые 3 часа) и метеоархив ([open_meteo_historical.py](../../../services/etl/collectors/open_meteo_historical.py)) по координатам ЦОД.
- **Функциональные и нефункциональные требования ([REQUIREMENTS.md](../../REQUIREMENTS.md), v1.1.0):**
  - [`FR-API-01..05`](../../REQUIREMENTS.md#1-функциональные-требования-functional-requirements--fr) (расчёт рекомендаций, валидация дедлайна `422`, возврат основной и fallback-рекомендации, реестр ЦОД); `FR-ENG-01..05` (динамический PUE с порогом Free Cooling $10^\circ\text{C}$, неделимое скользящее окно, жёсткий дедлайн, fallback по медиане за 3 недели); `FR-ETL-01..05` (сбор, DQ Gate, идемпотентный `UPSERT`); `FR-UI-01..03` (симулятор и визуализация экономии).
  - [`NFR-PERF-01..04`](../../REQUIREMENTS.md#2-нефункциональные-требования-non-functional-requirements--nfr) (p95 API $\le 200$ мс при 50 RPS, выборка БД $\le 10$ мс, ETL $\le 15$ с); `NFR-REL-02..03` (RTO $\le 30$ с, 100% ответов в режиме fallback); `NFR-SEC-01..03` (0 байт утечки метаданных, белый список FQDN в `egress`, Bearer-токен); `NFR-MAINT-01..03` (запуск `docker compose up -d`, покрытие $\ge 80\%$, логи в JSONL).
- **Требования к данным и критерии приёмки ([`DR-01..07`](../../REQUIREMENTS.md#3-требования-к-данным-data-requirements--dr)):** цены в диапазоне $[-500; +4000]$ EUR/MWh и 100% полнота суточной сетки, температура прогноза $[-50; +50]^\circ\text{C}$, транзакционная запись `jobs` + `recommendations`, маркировка интерполированных значений (`is_estimated = true`, [ADR-003](../../adr/ADR-003-dq-gate.md)), строгий `recommended_end <= deadline`.

---

## 4. Архитектура и реализация системы

Система построена по модульной микросервисной архитектуре On-Premise на стеке **Python 3.11, FastAPI, PostgreSQL 16, Nginx, HTML/CSS/JS, Docker Compose**:

```mermaid
flowchart TD
    ENTSOE["ENTSO-E API (цены Day-Ahead)"] -->|"GET /entsoe"| Egress["Шлюз egress (Nginx, белый список 3 маршрутов)"]
    OM["Open-Meteo API (погода)"] -->|"GET /forecast, /archive"| Egress
    Egress --> ETL["etl-worker (сбор + DQ Gate)"]
    ETL -->|"Запись цен, погоды, etl_dq_log"| DB["PostgreSQL 16 (7 таблиц + view)"]

    User["Пользователь (браузер)"] -->|"HTML/CSS/JS и запросы /api/"| Web["web (Nginx: статика + прокси /api/)"]
    Airflow["Оркестратор (Airflow)"] -->|"POST /api/v1/recommendations"| Web
    Web <-->|"Проксирование запросов и JSON-ответов"| API["api (FastAPI, Bearer-auth)"]
    API <-->|"Чтение цен, погоды, ЦОД; запись jobs и recommendations"| DB
    API <-->|"Ряды по ЦОД и расчёт окна"| Core["Расчетное ядро K3 (PUE + скользящее окно)"]
```

- **Состав компонентов и потоки данных ([docs/ARCHITECTURE.md](../../ARCHITECTURE.md)):**
  1. `etl-worker` ([run_prices.py](../../../services/etl/run_prices.py), [run_weather.py](../../../services/etl/run_weather.py), [scheduler.py](../../../services/etl/scheduler.py)): собирает цены и погоду через `egress`, валидирует и восстанавливает короткие пропуски в DQ Gate ([ADR-003](../../adr/ADR-003-dq-gate.md)), записывает в PostgreSQL, логирует нарушения в `etl_dq_log`.
  2. `postgres` ([infra/db/init.sql](../../../infra/db/init.sql), [ERD](../../data/ERD.md)): хранит 7 таблиц (`datacenters`, `entsoe_day_ahead_prices`, `open_meteo_forecast`, `open_meteo_historical_weather`, `jobs`, `recommendations`, `etl_dq_log`), представление `v_entsoe_prices_hourly` и сид 3 ЦОД (`DE-LU`, `FI`, `SE3`).
  3. `engine` ([engine.py](../../../services/engine/engine.py), [contracts.py](../../../services/engine/contracts.py), [K3](../../contracts/engine.md)): чистая расчётная библиотека по контракту K3 — считает динамический PUE, стоимость с учётом базового сценария и выбирает оптимальное непрерывное окно до дедлайна (при нехватке данных — `is_fallback = true`).
  4. `api` ([main.py](../../../services/api/main.py), [data.py](../../../services/api/data.py), [persistence.py](../../../services/api/persistence.py), [schemas.py](../../../services/api/schemas.py), [K4](../../contracts/api.md)): FastAPI-сервис с `POST /api/v1/recommendations`, `/health`, Swagger UI (`/docs`), Bearer-авторизацией и сохранением задачи и рекомендаций одной транзакцией ([ADR-002](../../adr/ADR-002-db-api-contract.md#5-как-api-пишет-задачи-и-рекомендации)).
  5. `web` ([index.html](../../../web/index.html), [script.js](../../../web/script.js), [mock-api.js](../../../web/mock-api.js)): Nginx ([web.conf](../../../infra/nginx/web.conf)) раздаёт статику веб-калькулятора (пока работает на моке `mock-api.js`) и проксирует запросы `/api/` и `/health`.
- **Реализованные функции:** полный цикл ETL + DQ для цен и погоды, схема БД, расчётное ядро K3, `POST /api/v1/recommendations`, Docker Compose из 5 контейнеров и JSONL-логирование с `trace_id`.

> **[Вставить скриншот в Word перед экспортом в PDF]:**
> 1. Экран веб-калькулятора EcoGrid Flow (`http://localhost:8080/`).
> 2. Документация Swagger UI (`http://localhost:8080/docs`) с эндпоинтом `POST /api/v1/recommendations`.
> 3. Вывод прогона автотестов (`pytest` / `ruff`) или успешного пайплайна GitHub Actions CI.

---

## 5. Масштабирование разработки

- **Модель масштабирования (теоретическая модель для нескольких команд, семинары 7–8):** продукт разделён на 4 функциональные области — **DATA** (сбор и хранение), **CORE** (расчётное ядро), **APP** (API и веб), **PLAT** (БД, CI, Compose, тестирование). Координация строится на облегчённой модели из **Nexus** и **LeSS**: один Product Owner и единый бэклог, фиксация межкомандных зависимостей контрактами K1–K4 до написания кода, владелец интеграции (PLAT) для сквозного приёмочного сценария и согласование сквозных изменений через ADR с обязательным approve затронутых команд.
- **Отличие от фактической организации учебной команды:** в первом семестре над проектом фактически работала одна учебная команда из **5 человек**, где каждый участник закрывал 1–2 функциональные области без найма отдельных команд и без формальных церемоний SAFe/Scrum (использовался Kanban с контрольными точками раз в 2 недели).

---

## 6. Тестирование

- **Стратегия ([семинар 9](https://fa.saas.sferaplatform.ru/knowledge/pages?id=1532)):** пирамида тестирования (ориентир 70% модульных / 20% интеграционных / 10% системных тестов + приёмочные сценарии), изоляция тестов от внешней сети и рабочей БД.
- **Автоматизированные тесты и проверки данных ([семинар 10](https://fa.saas.sferaplatform.ru/knowledge/pages?id=2191)):**
  - Модульные и контрактные тесты Python ([test_dq_gate.py](../../../services/etl/tests/test_dq_gate.py), [test_prices.py](../../../services/etl/tests/test_prices.py), [test_weather.py](../../../services/etl/tests/test_weather.py), [test_recommend.py](../../../services/engine/tests/test_recommend.py), [test_contract_boundary.py](../../../services/api/tests/test_contract_boundary.py)): на локальном прогоне **15.12.2026** пройдено **111 passed, 3 skipped** за `0.24s` (3 теста [test_dq_postgres.py](../../../services/etl/tests/test_dq_postgres.py) пропущены локально без `DQ_TEST_DSN`; в CI запускаются с `postgres:16`).
  - Тест веб-мока (`node --test` [mock-api.test.js](../../../web/mock-api.test.js)): **1 passed, 0 failed**.
  - Интеграционные BDD- и нагрузочные тесты API + PostgreSQL ([test_acceptance.py](../../../services/api/tests/integration/test_acceptance.py), [test_load.py](../../../services/api/tests/integration/test_load.py), задача `ID24_EGF-40`): реализованы и вмержены в `origin/develop` (`PR #22`).
- **Выявленные дефекты и повторные проверки:** исправлены несоответствие формулы PUE (`PR #15`), рассинхронизация параметра `pue` в контракте API–ядро (`PR #16`), замечания ревью в расчётном ядре (`PR #13`). Открытым остаётся несоответствие формы и мока веба финальному контракту K4 (`ID24_EGF-37`).

---

## 7. Эксплуатация и сопровождение

- **Показатели обслуживания и конфигурация ([семинар 11](https://fa.saas.sferaplatform.ru/knowledge/pages?id=2194)):** настроены healthchecks для `postgres`, `api`, `web`, `egress` (интервал 5 с, политика `restart: unless-stopped`), единый вывод логов в `stdout` в формате JSON Lines ([observability.py](../../../services/observability.py), [stream.py](../../../infra/logging/stream.py)) со сквозным `trace_id` и маскированием токенов. Конфигурация вынесена в `.env` (образец [.env.example](../../../.env.example)).
- **Инструкция запуска и восстановления:** развёртывание одной командой `docker compose up -d` ([docker-compose.yml](../../../docker-compose.yml)), проверка БД и справочника ЦОД, идемпотентное применение схемы [init.sql](../../../infra/db/init.sql), команды дозагрузки погоды и цен ([run_historical_weather.py](../../../services/etl/run_historical_weather.py), [run_prices.py](../../../services/etl/run_prices.py)), остановка `docker compose down` с сохранением данных в volume `postgres_data`.
- **Учебный сценарий инцидента ([семинар 12](https://fa.saas.sferaplatform.ru/knowledge/pages?id=2195)):** подготовлены runbooks для сбоев ENTSO-E, срабатывания DQ Gate и отказа БД/API. Проведена проверка обработки отказов источника цен и DQ на автотестах (`28 passed in 0.08s`); полномасштабный прогон падения контейнеров на живом Docker-стеке с замером RTO перенесён на этап финальной приёмки.

---

## 8. Управление версиями и поставка ПО

- **Правила Git и проверка изменений:** интеграционная ветка `develop`, релизная `master`, рабочие ветки `feature/ID24_EGF-NN-*` / `infra/*` / `docs/*`, обязательный PR с approve по матрице ревью ([CONTRIBUTING.md](../../../CONTRIBUTING.md), [семинар 13](https://fa.saas.sferaplatform.ru/knowledge/pages?id=2198)).
- **Непрерывная интеграция ([ci.yml](../../../.github/workflows/ci.yml)):** на каждый PR в `develop` GitHub Actions поднимает `postgres:16` и запускает `ruff check` и `pytest` с `DQ_TEST_DSN`.
- **Контейнеризация, безопасность и поставка ([docker-compose.yml](../../../docker-compose.yml), [ADR-004](../../adr/ADR-004-compose-egress.md), [семинар 14](https://fa.saas.sferaplatform.ru/knowledge/pages?id=2199)):** стек из 5 контейнеров разделён на 4 внутренние Docker-сети и 2 граничные; `egress` ([egress.conf](../../../infra/nginx/egress.conf)) разрешает только `GET` к 3 HTTPS-адресам (`web-api.tp.entsoe.eu`, `api.open-meteo.com`, `archive-api.open-meteo.com`); на контейнерах снят `NET_RAW`, отключён IPv6 и исходящий трафик с `web` ([start-web.sh](../../../infra/nginx/start-web.sh)); API защищён Bearer-токеном.
- **Возврат к предыдущей версии и ограничения:** откат выполняется переключением на предыдущий коммит/тег и `docker compose up -d --build` с сохранением `postgres_data`. Ограничения на 15.12.2026: `ADR-004` имеет статус «Предложено», отсутствует автоматический CD и сканирование образов/зависимостей в CI, релизный тег `v0.5` в `master` пока не выставлен.

---

## 9. Оценка качества и итоговый аудит

Допуск к выпуску 0.5 определяется прохождением `ruff`, `pytest`, реализацией Must-требований и соблюдением DoD ([семинары 15–16](https://fa.saas.sferaplatform.ru/knowledge/pages?id=2200)):

| Показатель качества | Целевое значение | Фактическое значение (15.12.2026) | Результат проверки / ссылка |
| :--- | :--- | :--- | :--- |
| Статический анализ Python (`ruff`) | 0 ошибок | **0 ошибок** (`All checks passed!`) | Локальный запуск `ruff check services tests infra/logging` |
| Модульные и контрактные тесты (`pytest`) | 100% pass без регрессий | **111 passed, 3 skipped** (`0.24s`, без `DQ_TEST_DSN`) | Локальный запуск `.venv-docs/bin/python -m pytest` |
| Интеграционные и нагрузочные тесты API + БД | Наличие и прохождение в CI | Реализованы и вмержены в `origin/develop` | `PR #22` (`ID24_EGF-40`), `services/api/tests/integration/` |
| Тест веб-мока (`node --test`) | 0 падений | **1 passed, 0 failed** | Локальный запуск `node --test web/mock-api.test.js` |
| Валидность конфигурации Docker Compose | 0 синтаксических ошибок | **Valid** (код возврата `0`) | Локальный запуск `docker compose config --quiet` |
| Закрытие задач спринта `release 0.5` | 100% задач релиза закрыто | **7 из 11** в статусе «Выполнено»/«Закрыто» по выгрузке от 15.12 (`ID24_EGF-32` вмержена в `develop` через PR #21; PR #24 по `-37`/`-38` и PR #25 по `-36` открыты на ревью) | Выгрузка «Сфера.Задачи» (`отчет/export (1).csv`, `export (2).csv`), [PR #21](https://github.com/Isnob/ecogrid_flow/pull/21), [PR #24](https://github.com/Isnob/ecogrid_flow/pull/24), [PR #25](https://github.com/Isnob/ecogrid_flow/pull/25) |

---

## 10. Результаты первого семестра

На **17.12.2026** техническое ядро системы реализовано и вмержено в `develop` (включая `ID24_EGF-32`, [PR #21](https://github.com/Isnob/ecogrid_flow/pull/21)), а доработки веб-интеграции и реестра ЦОД открыты в PR (#24, #25) и ожидают ревью; релизный тег `v0.5` в `master` ещё не выставлен. Инструкция запуска приведена в [`README.md`](../../../README.md) (`docker compose up -d`).

| Требование / функция | Статус реализации | Подтверждение / ссылка |
| :--- | :--- | :--- |
| Схема PostgreSQL 16 (7 таблиц, view, сид 3 ЦОД) | Реализовано (`develop`) | [`infra/db/init.sql`](../../../infra/db/init.sql), `ID24_EGF-22` (`PR #1`) |
| ETL-сбор цен ENTSO-E, погоды Open-Meteo, `--last-days` и DQ Gate | Реализовано (`develop`) | [`services/etl/`](../../../services/etl/run_prices.py), `ID24_EGF-28` (`PR #4`), `ID24_EGF-32` ([`PR #21`](https://github.com/Isnob/ecogrid_flow/pull/21)) |
| Расчётное ядро PUE + скользящее окно + fallback (K3) | Реализовано (`develop`) | [`services/engine/`](../../../services/engine/engine.py), `ID24_EGF-33` (`PR #13`) |
| REST API `POST /api/v1/recommendations`, `/health`, Swagger, auth (K4) | Реализовано (`develop`) | [`services/api/`](../../../services/api/main.py), `ID24_EGF-34` (`PR #17`) |
| Docker Compose, `egress`-фильтр, JSONL-логи, GitHub Actions CI | Реализовано (`develop`) | [`docker-compose.yml`](../../../docker-compose.yml), [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml), `ID24_EGF-35` (`PR #20`) |
| Интеграционные и нагрузочные тесты API + PostgreSQL | Реализовано (`develop`) | [`services/api/tests/integration/`](../../../services/api/tests/integration/test_acceptance.py), `ID24_EGF-40` (`PR #22`) |
| Веб-калькулятор (форма, мок K4 и подключение к FastAPI) | Реализовано в PR (ожидает merge в `develop`) | [`web/`](../../../web/index.html), `ID24_EGF-30` (`PR #14`), `ID24_EGF-37`/`-38` ([PR #24](https://github.com/Isnob/ecogrid_flow/pull/24)) |
| Административные эндпоинты реестра ЦОД (`/api/v1/datacenters`) | Реализовано в PR (ожидает merge в `develop`) | `ID24_EGF-36` ([PR #25](https://github.com/Isnob/ecogrid_flow/pull/25)) |

---

## 11. Вклад участников команды

| ФИО | Выполненные работы и результаты | Ссылки на задачи и материалы |
| :--- | :--- | :--- |
| Леонов Богдан Павлович | Организация команды и бэклог, семинары 1–2 и 4–9, материалы ТКУ1, `REQUIREMENTS.md`, `ARCHITECTURE.md`, `CONTRIBUTING.md`, исследование рынка (`53ec53b`), схема БД PostgreSQL и ERD (`231a430`, `c24cac4`), S2T `jobs`/`recommendations` (`8ef3c92`), ETL-воркеры погоды и цен (`ef2b3cd`, `34ae3bf`, `e9aa603`), финализация контрактов K3/K4 и `ADR-001..003` (`fa5dd75`), фиксы `PR #15`/`#16`, код-ревью и слияние PR `#1`–`#22`. | `ID24_EGF-22`, `-31`, `-32`; `PR #1`, `#12`, `#15`, `#16`; `infra/db/init.sql`, `services/etl/` |
| Зейферт Александр Сергеевич | Первичная настройка PostgreSQL (`9843c1e`), контракт API K4 (`b4ad2c5`), FastAPI-сервис `POST /api/v1/recommendations` (`a7aed6e`), полный стек `docker-compose.yml`, `egress`-фильтр (`ADR-004`), JSONL-логирование, GitHub Actions CI (`0fe95aa`) и эндпоинты реестра ЦОД (`PR #25`). | `ID24_EGF-16`, `-26`, `-34`, `-35`, `-36`; `PR #8`, `#17`, `#20`, `#25`; [`services/api/`](../../../services/api/main.py), [`docker-compose.yml`](../../../docker-compose.yml) |
| Томов Максим Сергеевич | Начальная вёрстка (`8d17c1f`), веб-калькулятор экономии и обновление дизайна (`4f3d24b`, `7fd1b36`), приведение веб-мока к контракту K4 и подключение калькулятора к FastAPI в `PR #24` (`d7d9d4b`). | `ID24_EGF-18`, `-30`, `-37`, `-38`; `PR #14`, `#24`; [`web/`](../../../web/index.html) |
| Антонова Арина Владиславовна | Полный каталог источников данных, исторические источники и раздел «Описание полей» (`c63241f`, `a9daad3`, `3df49fb`, `3139170`), контракт ядра K3 (`94daf9e`, `266dc9d`, `44b247f`), реализация расчётного ядра PUE + оптимизатора скользящего окна + fallback и тестов ядра (`5ab4620`..`adbe518`). | `ID24_EGF-25`, `-33`; `PR #13`; `services/engine/` |
| Витрик Григорий Сергеевич | Предварительное описание колонок (`988e0ea`, `32775fc`), исследование параметров PUE (`fd096e6`, `PR #2`), Data Quality Gate (`2165d5d`, `62ab575`, `bfe5b20`, `PR #4`), тесты и фикстуры ETL (`4612519`, `074a8a6`, `PR #9`), тесты контракта ядра K3 (`5ba65ee`, `PR #18`), интеграционные BDD и нагрузочные тесты API + PostgreSQL (`364c03d`, `PR #22`). | `ID24_EGF-24`, `-28`, `-29`, `-39`, `-40`; `PR #2`, `#4`, `#9`, `#18`, `#22`; `docs/research/pue.md`, `services/etl/tests/`, `services/api/tests/integration/` |

---

## 12. План работ на второй семестр

| Незавершенная задача / технический долг | Причина / приоритет | Ответственный |
| :--- | :--- | :--- |
| Ревью и слияние `PR #24` (выравнивание веба по K4 и подключение к FastAPI, `ID24_EGF-37`, `ID24_EGF-38`) | Реализовано на ветке, ожидает ревью и слияния в `develop`; высокий приоритет для закрытия v0.5 | Томов М. С. |
| Ревью и слияние `PR #25` (эндпоинты реестра ЦОД `/api/v1/datacenters`, `ID24_EGF-36`) и утверждение `ADR-004` | Реализовано на ветке, ожидает ревью и слияния в `develop`; средний приоритет | Зейферт А. С. |
| Выставление тега `v0.5` в `master` и живой прогон учебного инцидента на Compose-стеке | Зависит от слияния PR #24, #25; высокий приоритет | Леонов Б. П., Витрик Г. С. |
| ML-модель прогноза цен на 3–7 дней, учёт $CO_2$ и провайдер для Apache Airflow (Release 1.0) | Плановый объём второго семестра | Антонова А. В., Леонов Б. П., Зейферт А. С. |

---

## Заключение

Цель первого семестра достигнута в части создания базового работоспособного ядра On-Premise системы **EcoGrid Flow**: спроектирована и реализована БД PostgreSQL 16, сбор и проверка качества данных ENTSO-E и Open-Meteo, расчётное ядро с динамическим PUE и оптимизацией окна, REST API с авторизацией и транзакционным сохранением, а также изолированный стек Docker Compose и CI-пайплайн. На **17.12.2026** задача `ID24_EGF-32` (`--last-days` и индекс `recommendations`) уже вмержена в `develop` (`PR #21`), а интеграция веб-интерфейса с FastAPI (`PR #24`) и эндпоинты `/api/v1/datacenters` (`PR #25`) реализованы на ветках и ожидают ревью перед выставлением тега `v0.5`. Команда и архитектура полностью готовы к закрытию релиза 0.5 и переходу к реализации Release 1.0 во втором семестре.

**Отчет подготовил:** руководитель проекта Леонов Богдан Павлович  
**Дата:** 17.12.2026
