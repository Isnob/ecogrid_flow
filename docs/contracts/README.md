<p align="center">
  <img src="../assets/banner-contracts.svg" alt="Контракты сервисов EcoGrid Flow" width="100%" />
</p>

<p align="center">
  <a href="../../README.md">Overview</a> &nbsp;·&nbsp;
  <a href="../ARCHITECTURE.md">Архитектура</a> &nbsp;·&nbsp;
  <a href="../REQUIREMENTS.md">Требования</a> &nbsp;·&nbsp;
  <strong>Контракты</strong> &nbsp;·&nbsp;
  <a href="../data/ERD.md">Данные и ERD</a> &nbsp;·&nbsp;
  <a href="../adr/README.md">ADR</a> &nbsp;·&nbsp;
  <a href="../research/pue.md">Исследования</a> &nbsp;·&nbsp;
  <a href="../../CONTRIBUTING.md">Процессы</a>
</p>

<br />

# Контракты

Межсервисные контракты EcoGrid Flow и ссылки на исполняемые Pydantic-модели. Правила владения и ревью контрактов — в [ARCHITECTURE, п. 3](../ARCHITECTURE.md#3-контракты-между-частями).

<br />

## Реестр контрактов

| Контракт | Документация и код | Пишет | Ревьюит | Состояние |
| :--- | :--- | :---: | :---: | :--- |
| **K1. Внешние источники** | [S2T_open_meteo](../data/s2t/S2T_open_meteo.md), [S2T_jobs](../data/s2t/S2T_jobs.md), [S2T_recommendations](../data/s2t/S2T_recommendations.md) | Богдан | Григорий | Сборщики в `develop` |
| **K2. Схема БД** | [ERD.md](../data/ERD.md), [`infra/db/init.sql`](../../infra/db/init.sql) | Богдан | Александр, Григорий | Готово (`v1`) |
| **K3. Вход и выход расчётного ядра** | [engine.md](engine.md), [`services/engine/contracts.py`](../../services/engine/contracts.py) | Арина | Александр | Контракт в `develop` |
| **K4. REST API** | [api.md](api.md), [`services/api/schemas.py`](../../services/api/schemas.py) | Александр | Максим, Григорий | Контракт в `develop` |

<br />

> [!NOTE]
> **Обязательный состав любого контракта:**
> - передаваемые поля, типы, единицы измерения и обязательность;
> - воспроизводимый пример входа и выхода;
> - перечень ошибок и формат их возврата;
> - ссылки на требования и ADR (для ядра — [ADR-001](../adr/ADR-001-engine-input-data.md)).
