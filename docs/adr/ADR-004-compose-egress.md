<p align="center">
  <img src="../assets/banner-guide.svg" alt="ADR-004 — Исходящий трафик Docker Compose" width="100%" />
</p>

<p align="center">
  <a href="../../README.md">Overview</a> &nbsp;·&nbsp;
  <a href="../ARCHITECTURE.md">Архитектура</a> &nbsp;·&nbsp;
  <a href="README.md">Все ADR</a> &nbsp;·&nbsp;
  <a href="ADR-001-engine-input-data.md">ADR-001</a> &nbsp;·&nbsp;
  <a href="ADR-002-db-api-contract.md">ADR-002</a> &nbsp;·&nbsp;
  <a href="ADR-003-dq-gate.md">ADR-003</a> &nbsp;·&nbsp;
  <strong>ADR-004</strong>
</p>

<br />

# ADR-004. Исходящий трафик Docker Compose

| Поле | Значение |
| :--- | :--- |
| **Статус** | Предложено |
| **Задача** | `ID24_EGF-35` |
| **Связанное требование** | [`NFR-SEC-02`](../REQUIREMENTS.md#23-информационная-безопасность-security--privacy) |

## Контекст

API, PostgreSQL и веб-сервер обрабатывают данные клиента внутри контура. Для фоновой загрузки цен и погоды нужен HTTPS-доступ к трём внешним адресам по [`NFR-SEC-02`](../REQUIREMENTS.md#23-информационная-безопасность-security--privacy).

## Решение

* ETL обращается к внутреннему шлюзу `egress` ([egress.conf](../../infra/nginx/egress.conf)). Он принимает GET на трёх фиксированных маршрутах и отправляет их на порт 443 с проверкой TLS-сертификатов.
* `/entsoe` ведёт к `web-api.tp.entsoe.eu/api`, `/forecast` — к `api.open-meteo.com/v1/forecast`, `/archive` — к `archive-api.open-meteo.com/v1/archive`. Адрес назначения задаётся конфигурацией Nginx. Шлюз отклоняет прочие маршруты и перенаправления поставщиков.
* Для цен используется адрес из коллектора и [документации ENTSO-E](https://transparencyplatform.zendesk.com/hc/en-us/articles/15696643163924-Request-Methods). Требование приведено в соответствие с действующим адресом поставщика.
* API, PostgreSQL и ETL работают во внутренних Docker-сетях ([docker-compose.yml](../../docker-compose.yml)). Порты веба, API и PostgreSQL публикует контейнер `web` ([web.conf](../../infra/nginx/web.conf), [stream.conf](../../infra/nginx/stream.conf)). Его стартовый скрипт ([start-web.sh](../../infra/nginx/start-web.sh)) запрещает новые исходящие IPv4-соединения через интерфейс входящего трафика. IPv6 на `web` отключён. После установки правила Nginx запускается без `NET_ADMIN`. Ответы на входящие соединения и проксирование к внутренним сервисам разрешены.
* Шлюз ETL подключён к отдельной внешней сети. Он не публикует порты и не принимает трафик от API или веб-сервера. Исходящая маршрутизация между его интерфейсами отключена.

Шлюз и Docker-хост входят в доверенную часть развёртывания. Правила применяются к стеку Compose. Для запуска коллекторов вне него сетевые ограничения задаёт окружение запуска.
