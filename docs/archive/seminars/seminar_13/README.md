# Семинар 13. Управление версиями и непрерывная интеграция

**Дата:** 15.12.2026  
**Статус:** Настроено и активно используется в репозитории ([CONTRIBUTING.md](../../../../CONTRIBUTING.md), [.github/workflows/ci.yml](../../../../.github/workflows/ci.yml))  
**Владелец процесса и CI:** Александр Зейферт (Lead Backend / DevOps), Богдан Леонов (Team Lead / PO)

---

## 1. Модель ветвления и правила работы с Git

Правила зафиксированы в [CONTRIBUTING.md](../../../../CONTRIBUTING.md):

| Элемент | Правило в EcoGrid Flow |
| :--- | :--- |
| **Основные ветки** | `master` — релизы; `develop` — основная интеграционная ветка разработки (прямые коммиты запрещены) |
| **Рабочие ветки** | `feature/ID24_EGF-NN-кратко` (код), `infra/ID24_EGF-NN-кратко` (инфраструктура/CI), `docs/ID24_EGF-NN-кратко` (документация) |
| **Коммиты** | Conventional-префиксы: `feat:`, `fix:`, `docs:`, `test:`, `chore:` |
| **Pull Request** | Все изменения в `develop` идут через PR с указанием ключа задачи `ID24_EGF-NN` и минимум одним `approve` по матрице ревью |
| **Контракты и ADR** | Изменения контрактов K1–K4 ([ARCHITECTURE](../../../ARCHITECTURE.md#3-контракты-между-частями)) и схемы БД ревьюятся потребителем; сквозные решения оформляются как ADR в [`docs/adr/`](../../../adr/ADR-001-engine-input-data.md) |
| **Репозитории** | Основное зеркало разработки и CI — GitHub (`Isnob/ecogrid_flow`), синхронизация со «Сфера.Код» (`ID24_EGF/ecoGrid_repo.git`) |

```mermaid
flowchart TD
    A["Ветка feature / infra / docs от develop"] --> B["Коммиты с ключом ID24_EGF-NN"]
    B --> C["Pull Request в develop"]
    C --> D["GitHub Actions CI: ruff + pytest + postgres:16"]
    D --> E{"CI зеленый и есть approve?"}
    E -- "Нет" --> B
    E -- "Да" --> F["Merge в develop и перевод задачи в Done"]
```

---

## 2. Непрерывная интеграция (GitHub Actions CI)

Файл пайплайна: [`.github/workflows/ci.yml`](../../../../.github/workflows/ci.yml).

- **Триггер:** `pull_request` в ветку `develop`.
- **Сервисный контейнер:** `postgres:16` (`ecogrid` / `ecogrid_ci`) с healthcheck `pg_isready`.
- **Шаги проверки:**
  1. Checkout кода и установка Python `3.11` с кешированием `pip`.
  2. Установка тестовых зависимостей ([`services/etl/tests/requirements.txt`](../../../../services/etl/tests/requirements.txt), [`services/engine/tests/requirements.txt`](../../../../services/engine/tests/requirements.txt), `ruff==0.17.6`).
  3. Статический анализ кода: `python -m ruff check services tests infra/logging`.
  4. Прогон автотестов: `python -m pytest services/etl/tests services/engine/tests tests/engine services/api/tests` с переменной `DQ_TEST_DSN` для проверки PostgreSQL ([test_dq_postgres.py](../../../../services/etl/tests/test_dq_postgres.py)).

---

## 3. Протокол локальной проверки CI-команд (15.12.2026)

| Проверка | Команда | Фактический результат |
| :--- | :--- | :--- |
| **Линтер Python** | `ruff check services tests infra/logging` (`ruff 0.17.4`) | `All checks passed!` (код возврата `0`) |
| **Pytest (без внешнего PostgreSQL)** | `.venv-docs/bin/python -m pytest services/etl/tests services/engine/tests tests/engine services/api/tests` | `111 passed, 3 skipped in 0.24s` (код возврата `0`) |
| **Тест веб-мока** | `node --test web/mock-api.test.js` ([mock-api.test.js](../../../../web/mock-api.test.js)) | `1 passed, 0 failed` (код возврата `0`) |

**Ограничения:** Интеграционный прогон с живым `postgres:16` (`DQ_TEST_DSN`) выполняется в GitHub Actions CI, но локально 15.12.2026 не запускался; JS-тест `web/mock-api.test.js` и проверка `docker compose config` пока не включены в `.github/workflows/ci.yml`. Тег `v0.5` в ветке `master` на 15.12.2026 ещё не выставлен.
