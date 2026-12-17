<p align="center">
  <img src="../assets/banner-guide.svg" alt="Архитектурные решения (ADR) EcoGrid Flow" width="100%" />
</p>

<p align="center">
  <a href="../../README.md">Overview</a> &nbsp;·&nbsp;
  <a href="../ARCHITECTURE.md">Архитектура</a> &nbsp;·&nbsp;
  <a href="../REQUIREMENTS.md">Требования</a> &nbsp;·&nbsp;
  <a href="../contracts/README.md">Контракты</a> &nbsp;·&nbsp;
  <a href="../data/ERD.md">Данные и ERD</a> &nbsp;·&nbsp;
  <strong>ADR</strong> &nbsp;·&nbsp;
  <a href="../research/pue.md">Исследования</a> &nbsp;·&nbsp;
  <a href="../../CONTRIBUTING.md">Процессы</a>
</p>

<br />

# Архитектурные решения (ADR)

Журнал сквозных инженерных решений **EcoGrid Flow**, затрагивающих несколько компонентов системы или межсервисные контракты. Новое решение оформляется в статусе «Предложено» и переходит в «Принято» после PR с ревью всех затронутых сторон ([CONTRIBUTING](../../CONTRIBUTING.md)).

<br />

| ID | Решение | Статус | Затрагивает |
| :--- | :--- | :---: | :--- |
| [**ADR-001**](ADR-001-engine-input-data.md) | Входные данные расчётного ядра: UTC, почасовая сетка, Primary vs 21d Fallback, `base_pue` при отсутствии погоды | Принято | `K2`, `K3`, `K4` |
| [**ADR-002**](ADR-002-db-api-contract.md) | Контракт БД ↔ API: владение таблицами, гарантии ETL, атомарная запись `jobs` + `recommendations` | Принято | `K2`, `K4` |
| [**ADR-003**](ADR-003-dq-gate.md) | Data Quality Gate: диапазоны, журнал `etl_dq_log`, восстановление пропусков ≤ 1 ч (`boundary_mean`) и `is_estimated` | Принято | `K1`, `K2`, `K3` |
| [**ADR-004**](ADR-004-compose-egress.md) | Фиксированные HTTPS-маршруты ETL (`egress` FQDN whitelist) и сетевое разделение контейнеров | Предложено | Infra, `NFR-SEC-02` |
