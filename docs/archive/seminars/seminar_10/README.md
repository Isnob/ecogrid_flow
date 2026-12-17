# Семинар 10. Автоматизация тестирования и дефекты

**Дата:** 15.12.2026  
**Статус:** Оформлено на базе реализованных автотестов и локального прогона  
**Владелец тестирования:** Григорий Витрик (QA Engineer)

---

## 1. Инвентарь автоматизированных тестов

Автоматизированные проверки в репозитории покрывают ETL, Data Quality Gate, расчётное ядро (контракт K3), границы контракта API (K4), структурированное логирование и веб-мок:

| Модуль / слой | Путь в репозитории | Что проверяется |
| :--- | :--- | :--- |
| **ETL: цены ENTSO-E** | [services/etl/tests/test_prices.py](../../../../services/etl/tests/test_prices.py) | Парсинг XML (`PT15M`, `PT60M`, переходы DST 23ч/25ч), отрицательные цены, отсутствие данных (`NoData`), ошибки HTTP 200/401, невалидный/отсутствующий токен, отсутствие утечки токена в исключениях, `--last-days` |
| **ETL: погода Open-Meteo** | [services/etl/tests/test_weather.py](../../../../services/etl/tests/test_weather.py) | Нормализация прогноза и архива, несогласованность массивов, границы и пропуски |
| **ETL: DQ Gate** | [services/etl/tests/test_dq_gate.py](../../../../services/etl/tests/test_dq_gate.py) | Пустые интервалы, восстановление внутренних пропусков до 1 часа ([ADR-003](../../../adr/ADR-003-dq-gate.md)), отклонение длинных разрывов, логирование выбросов, контракт UPSERT |
| **ETL: интеграция с PostgreSQL** | [services/etl/tests/test_dq_postgres.py](../../../../services/etl/tests/test_dq_postgres.py) | Реальная запись в PostgreSQL 16 (включается переменной `DQ_TEST_DSN`; в CI запускается с сервисным контейнером `postgres:16`) |
| **Расчётное ядро (K3)** | [test_contracts.py](../../../../services/engine/tests/test_contracts.py), [test_recommend.py](../../../../services/engine/tests/test_recommend.py), [test_engine.py](../../../../tests/engine/test_engine.py) | Модель PUE (free cooling / chiller cooling), скользящее окно, дедлайн, fallback по медиане за 3 недели ([ADR-001](../../../adr/ADR-001-engine-input-data.md#2-горизонт-расчета-fallback-и-формат-результата)), граничные случаи |
| **API (границы и логи)** | [test_contract_boundary.py](../../../../services/api/tests/test_contract_boundary.py), [test_observability.py](../../../../services/api/tests/test_observability.py) | Сохранение секунд при передаче `baseline_start` в ядро K3, маскирование секретов и формат JSONL-логов |
| **Веб-мок** | [web/mock-api.test.js](../../../../web/mock-api.test.js) | Локальный расчёт и формат ответа мок-API веб-калькулятора |
| **Интеграция API + БД + нагрузка (вмержено в `origin/develop`)** | `services/api/tests/integration/` (PR #22, `ID24_EGF-40`) | Приёмочные сценарии BDD и нагрузочный тест `test_load.py` против PostgreSQL |

---

## 2. Протокол локального прогона проверок (15.12.2026)

Локальный прогон выполнен в корне `ecogrid_repo/` (ветка `feature/ID24_EGF-32-prices-backfill-and-schema`) без поднятого внешнего PostgreSQL (`DQ_TEST_DSN` не задан):

| Проверка | Команда | Результат |
| :--- | :--- | :--- |
| **Python-линтер** | `ruff check services tests infra/logging` (`ruff 0.17.4`) | `All checks passed!` (код возврата `0`) |
| **Pytest (ETL, Engine, API)** | `.venv-docs/bin/python -m pytest services/etl/tests services/engine/tests tests/engine services/api/tests` | **111 passed, 3 skipped** за `0.24s` (`3 skipped` — `test_dq_postgres.py` без `DQ_TEST_DSN`, код возврата `0`) |
| **Веб-мок (Node.js)** | `node --test web/mock-api.test.js` | **1 passed, 0 failed** за `38.8 ms` (код возврата `0`) |

Полный прогон с PostgreSQL 16 настраивается в GitHub Actions ([`.github/workflows/ci.yml`](../../../../.github/workflows/ci.yml)), где сервис `postgres:16` передаётся через `DQ_TEST_DSN`.

---

## 3. Реестр выявленных и исправленных дефектов

| Дефект / несоответствие | Как обнаружено | Решение и подтверждение | Статус |
| :--- | :--- | :--- | :--- |
| Несоответствие формулы и `base_pue` сида исследованию PUE | Ревью кода и документации ([`docs/research/pue.md`](../../../research/pue.md)) | Приведено к единой модели в PR #15 (`fix/align-pue-model`, коммит `4c2eb8c`) | Закрыто |
| Рассинхронизация параметра `pue` в `search_timelines` и граничных тестах | Интеграция API с [контрактом K3](../../../contracts/engine.md) | Удалён лишний параметр и выровнены контрактные тесты в PR #16 (`fix/align-search-timelines-contract`, коммит `5273c78`) | Закрыто |
| Ошибки ревью в расчётном ядре (вход `recommend()`, округление секунд baseline, недоступное окно) | Ревью PR #13 (`ID24_EGF-33`) | Исправления `b28f6c7`, `adbe518`, добавлен тест `7bc517c` ([engine.py](../../../../services/engine/engine.py)); вмержено в `develop` | Закрыто |
| Несоответствие формы и мок-ответа веба финальному контракту K4 (`schemas.py`) | Сверка [`web/mock-api.js`](../../../../web/mock-api.js) и [`services/api/schemas.py`](../../../../services/api/schemas.py) | Правка мока под K4 выполнена на ветках `ID24_EGF-30-k4-web-mock-fix` и `ID24_EGF-30-live-api-integration` ([PR #24](https://github.com/Isnob/ecogrid_flow/pull/24), Томов М. С.), ожидает ревью и слияния в `develop` | Открыто (ожидает merge PR #24 в `develop`) |
| Отсутствие `recommendations` unique index и `--last-days` бэкфилла цен | Проверка схемы БД под API (`ID24_EGF-32`) | Реализовано и вмержено в `develop` через [PR #21](https://github.com/Isnob/ecogrid_flow/pull/21) (коммиты `e9aa603`, `d735dc8`, `9fac943`) | Закрыто (код в `develop`) |
