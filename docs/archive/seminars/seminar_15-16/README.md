# Семинары 15–16. Качество, аудит и версия 0.5

**Дата аудита:** 15.12.2026  
**Статус версии 0.5:** Техническое ядро (ETL, БД, Engine K3, API K4, Compose/CI, интеграционные тесты API) реализовано в `origin/develop`; интеграция веба с живым API, админка ЦОД, дозагрузка архива цен и финальный тег `v0.5` находятся в завершающей стадии / переносятся в технический долг.

---

## 1. Условия допуска к выпуску (Release 0.5 Gate)

1. Реализация Must-требований из [`docs/REQUIREMENTS.md`](../../../REQUIREMENTS.md) (сбор цен/погоды, [DQ Gate](../../../adr/ADR-003-dq-gate.md), [расчётное ядро K3](../../../../services/engine/engine.py) с [fallback](../../../adr/ADR-001-engine-input-data.md#2-горизонт-расчета-fallback-и-формат-результата), [`POST /api/v1/recommendations`](../../../../services/api/main.py), [Docker Compose On-Premise](../../../../docker-compose.yml)).
2. Прохождение статического анализа `ruff` без ошибок и автотестов `pytest` / `node --test` ([CI](../../../../.github/workflows/ci.yml)).
3. Соблюдение `Definition of Done` ([CONTRIBUTING.md](../../../../CONTRIBUTING.md)): PR в `develop`, ревью, обновление `docs/` при изменении контрактов.
4. Фиксация релизного состояния в `master` тегом `v0.5`.

---

## 2. Сводная таблица аудита качества (на 15.12.2026)

| Показатель качества | Целевое значение | Фактическое значение (15.12.2026) | Подтверждение |
| :--- | :--- | :--- | :--- |
| **Линтер Python (`ruff`)** | 0 ошибок | **0 ошибок** (`All checks passed!`) | Локальный прогон `ruff check services tests infra/logging` (`ruff 0.17.4`) |
| **Юнит- и контрактные тесты (`pytest`)** | 100% pass без регрессий | **111 passed, 3 skipped** за `0.24s` (`test_dq_postgres.py` пропущены без `DQ_TEST_DSN`) | Локальный прогон `.venv-docs/bin/python -m pytest` |
| **Интеграционные и нагрузочные тесты API + PostgreSQL** | Реализованы и проходят в CI | Реализованы и вмержены в `origin/develop` (PR #22, `ID24_EGF-40`) | [`services/api/tests/integration/test_acceptance.py`](../../../../services/api/tests/integration/test_acceptance.py), [`test_load.py`](../../../../services/api/tests/integration/test_load.py) |
| **Тест веб-мока (`node --test`)** | 0 падений | **1 passed, 0 failed** (`38.8 ms`) | Локальный прогон `node --test` [`web/mock-api.test.js`](../../../../web/mock-api.test.js) |
| **Валидность Docker Compose** | Сборка без синтаксических ошибок | **Valid** (код возврата `0`) | Локальный прогон `docker compose config --quiet` ([`docker-compose.yml`](../../../../docker-compose.yml)) |
| **Готовность задач Release 0.5 в «Сфера.Задачи»** | 100% закрыто к релизу | **7 из 11** задач релиза в статусе «Выполнено»/«Закрыто», 2 «В работе», 2 «Создано» | Выгрузка `отчет/export (1).csv`, `export (2).csv` |
| **Полнота исторического архива цен ENTSO-E** | 3 года / 21 день fallback | Код `--last-days` и уникальный индекс `recommendations` вмержены в `develop` (`PR #21`); полная живая выгрузка за 3 года отложена до наличия боевого токена | [`PR #21`](https://github.com/Isnob/ecogrid_flow/pull/21) (`e9aa603`, `d735dc8`, `9fac943`) |

---

## 3. Фактический статус версии 0.5 и оставшиеся работы

**Что реализовано и вмержено в `develop` / `origin/develop`:**
- Схема PostgreSQL 16 (7 таблиц, представление `v_entsoe_prices_hourly`, сид 3 ЦОД `DE-LU`, `FI`, `SE3` — [init.sql](../../../../infra/db/init.sql), [ERD](../../../data/ERD.md)).
- ETL-воркеры ENTSO-E ([run_prices.py](../../../../services/etl/run_prices.py)) и Open-Meteo ([run_weather.py](../../../../services/etl/run_weather.py)) с Data Quality Gate ([ADR-003](../../../adr/ADR-003-dq-gate.md)) и планировщиком ([scheduler.py](../../../../services/etl/scheduler.py)).
- Расчётное ядро ([engine.py](../../../../services/engine/engine.py), [contracts.py](../../../../services/engine/contracts.py)) по [контракту K3](../../../contracts/engine.md) (динамический PUE, скользящее окно, fallback по 3-недельной медиане).
- REST API ([main.py](../../../../services/api/main.py), [schemas.py](../../../../services/api/schemas.py)) по [контракту K4](../../../contracts/api.md): `POST /api/v1/recommendations`, `/health`, Swagger UI, Bearer-авторизация, транзакционная запись `jobs` + `recommendations` ([persistence.py](../../../../services/api/persistence.py)).
- Docker Compose из 5 сервисов ([docker-compose.yml](../../../../docker-compose.yml)) с `egress`-фильтрацией ([ADR-004](../../../adr/ADR-004-compose-egress.md)), JSONL-логированием (`trace_id`, [observability.py](../../../../services/observability.py)) и GitHub Actions CI ([ci.yml](../../../../.github/workflows/ci.yml)).
- Статический веб-калькулятор на моке ([web/index.html](../../../../web/index.html), [web/mock-api.js](../../../../web/mock-api.js)).
- Интеграционные и нагрузочные тесты API + PostgreSQL (`ID24_EGF-40`, PR #22 в `origin/develop`, [test_acceptance.py](../../../../services/api/tests/integration/test_acceptance.py)).

**Что не завершено на 17.12.2026 (в открытых PR / плане на 2-й семестр):**
1. `ID24_EGF-32` — код (`--last-days` и уникальный индекс `recommendations`) вмержен в `develop` ([PR #21](https://github.com/Isnob/ecogrid_flow/pull/21)); остаётся разовая живая загрузка полного 3-летнего архива цен при наличии боевого токена ENTSO-E.
2. `ID24_EGF-37` и `ID24_EGF-38` — приведение веб-формы к контракту K4 и переключение на живой `POST /api/v1/recommendations` реализованы в [PR #24](https://github.com/Isnob/ecogrid_flow/pull/24), ожидается ревью и слияние в `develop`.
3. `ID24_EGF-36` — административные эндпоинты реестра ЦОД (`/api/v1/datacenters`) реализованы в [PR #25](https://github.com/Isnob/ecogrid_flow/pull/25), ожидается ревью и слияние в `develop`.
4. Провести живой прогон учебного сценария инцидента на Docker-стеке и зафиксировать релизный тег `v0.5` в `master`.
