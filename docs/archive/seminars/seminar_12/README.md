# Семинар 12. Управление инцидентами

**Дата:** 15.12.2026  
**Статус:** Runbooks и учебный сценарий отказа проверены на автотестах; живой прогон на Compose-стеке запланирован на приёмку v0.5  
**Ответственные:** Богдан Леонов (ETL/данные), Александр Зейферт (API/Compose), Григорий Витрик (верификация)

---

## 1. Классификация инцидентов и порядок эскалации

| Уровень | Критерий | Время реакции | Ответственный |
| :---: | :--- | :--- | :--- |
| **P1 (Критический)** | Отказ `api` или `postgres`, потеря целостности данных, утечка секретов/метаданных | Немедленно | Александр Зейферт, Богдан Леонов |
| **P2 (Высокий)** | Недоступность ENTSO-E / Open-Meteo, массовое срабатывание DQ Gate, переход API на fallback | В течение рабочего дня | Богдан Леонов, Григорий Витрик |
| **P3 (Средний)** | Локальный сбой веб-портала при работоспособном API, предупреждения по единичным пропускам погоды | По плану спринта | Максим Томов / профильный владелец |

```mermaid
flowchart TD
    A["Обнаружение сбоя в логах JSONL или healthcheck"] --> B{"Затронут API или БД?"}
    B -- "Да (P1)" --> C["Диагностика docker compose ps и логов по trace_id"]
    B -- "Нет, сбой ETL/DQ (P2)" --> D["Проверка etl_dq_log и статуса egress"]
    C --> E["Перезапуск сервиса или откат к предыдущему релизу"]
    D --> F["Переключение на 3-недельный fallback / ручной бэкфилл"]
    E --> G["Повторная проверка /health и фиксация постмортема"]
    F --> G
```

---

## 2. Runbooks для типовых сбоев

### Сценарий А. Сбой или отсутствие данных ENTSO-E (`NoData`, HTTP 401/5xx)
1. Проверить логи `etl-worker` и `egress`: `docker compose logs --no-log-prefix etl-worker egress` ([entso_e_days_ahead.py](../../../../services/etl/collectors/entso_e_days_ahead.py), [egress.conf](../../../../infra/nginx/egress.conf)).
2. Убедиться, что в `.env` (шаблон [.env.example](../../../../.env.example)) задан действующий `ENTSOE_API_TOKEN` и `egress` возвращает `200` на `/health`.
3. На время восстановления внешнего источника система продолжает отвечать в режиме **Fallback** (`is_fallback = true` по медиане за 3 предшествующие недели, [ADR-001](../../../adr/ADR-001-engine-input-data.md#2-горизонт-расчета-fallback-и-формат-результата)).
4. После восстановления доступа выполнить догрузку: `docker compose run --rm etl-worker python run_prices.py --last-days 21` ([run_prices.py](../../../../services/etl/run_prices.py)).

### Сценарий Б. Срабатывание Data Quality Gate (аномалии или длинные пропуски)
1. Проверить записи в таблице [`etl_dq_log`](../../../data/ERD.md#происхождение-данных-и-журнал) за проблемный период ([init.sql](../../../../infra/db/init.sql)).
2. Пропуски до 1 часа интерполируются автоматически с маркировкой `is_estimated = true` ([ADR-003](../../../adr/ADR-003-dq-gate.md)); более длинные разрывы не подменяются нулями, а партия отклоняется/логируется.
3. При ложном срабатывании по вине провайдера — повторить загрузку после публикации исправленных данных на ENTSO-E.

### Сценарий В. Отказ PostgreSQL или ошибки API (`401` / `422` / `503`)
1. Проверить состояние контейнера `postgres` и `api` (`docker compose ps`, [docker-compose.yml](../../../../docker-compose.yml)).
2. При `401 Unauthorized` сверить заголовок `Authorization: Bearer <API_TOKEN>` с `.env` ([main.py](../../../../services/api/main.py)).
3. При `422 Unprocessable Entity` проверить входные границы `deadline >= earliest_start + duration_minutes` и допустимость `preferred_datacenter_id` ([schemas.py](../../../../services/api/schemas.py)).
4. При падении контейнера убедиться, что политика `restart: unless-stopped` восстановила сервис и `/health` отвечает `200 OK`.

---

## 3. Учебный сценарий инцидента и протокол проверки (15.12.2026)

**Сценарий:** Внешний источник цен ENTSO-E возвращает документ «нет данных» (`A03`/пустой ответ), HTTP `401`, сетевую ошибку с токеном в URL, либо партию с выбросами и разрывами более 1 часа. Одновременно проверяется граница передачи данных между API и расчётным ядром.

**Фактический прогон автотестов отказа (`15.12.2026`):**
```shell
.venv-docs/bin/python -m pytest services/etl/tests/test_prices.py services/etl/tests/test_dq_gate.py services/api/tests/test_contract_boundary.py -v
```
- **Результат:** `28 passed in 0.08s` (код возврата `0`).
- **Подтверждённые кейсы поведения при отказе:**
  - `test_no_data_document`, `test_no_data_and_http_error_are_distinct[200]`, `test_no_data_and_http_error_are_distinct[401]` ([test_prices.py](../../../../services/etl/tests/test_prices.py)) — корректное разделение «данные ещё не опубликованы» и HTTP-ошибки;
  - `test_invalid_token`, `test_missing_token_prevents_request`, `test_network_exception_does_not_expose_token` ([test_prices.py](../../../../services/etl/tests/test_prices.py)) — блокировка запроса без токена и маскирование токена при сетевых исключениях;
  - `test_empty_prices_report_whole_range`, `test_invalid_price_logged_and_replaced`, `test_long_gap_and_missing_edges` ([test_dq_gate.py](../../../../services/etl/tests/test_dq_gate.py)) — регистрация выбросов и разрывов в DQ Gate без подмены невалидных значений;
  - `test_default_baseline_preserves_seconds_at_the_engine_boundary` ([test_contract_boundary.py](../../../../services/api/tests/test_contract_boundary.py)) — сохранение точности до секунд на границе API ↔ ядро K3.

**Ограничение:** Полномасштабный учебный инцидент с искусственным отключением контейнеров в живом Docker Compose стеке и замером фактического RTO ($\le 30$ с) на данном этапе не проводился и вынесен в приёмку Release 0.5.
