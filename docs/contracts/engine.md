<p align="center">
  <img src="../assets/banner-contracts.svg" alt="Контракт K3 расчётного ядра" width="100%" />
</p>

<p align="center">
  <a href="../../README.md">Overview</a> &nbsp;·&nbsp;
  <a href="../ARCHITECTURE.md">Архитектура</a> &nbsp;·&nbsp;
  <a href="README.md">Все контракты</a> &nbsp;·&nbsp;
  <strong>K3 · Ядро</strong> &nbsp;·&nbsp;
  <a href="api.md">K4 · REST API</a>
</p>

<br />

# Контракт расчётного ядра (K3)

Контракт **K3** отделяет расчётное ядро от БД и REST API. API собирает почасовые ряды из PostgreSQL, формирует `EngineRequest` и передаёт его в `recommend(...)`. Ядро возвращает `EngineResponse`, который API сохраняет и отдаёт клиенту почти без преобразований.

<p align="center">
  <img src="../assets/pue-economics.svg" alt="Модель PUE и поиск окна в расчётном ядре" width="100%" />
</p>

## Что принимает ядро

`EngineRequest` содержит параметры задачи, ограничения по зонам и список
дата-центров. Для каждого ЦОД API передает почасовые строки:

- `price_eur_per_mwh` — цена электричества, включая отрицательные спотовые цены;
- `temperature_c` — температура для расчета PUE;
- `price_is_estimated` — признак, что цена получена fallback-оценкой.

Все даты и время должны быть в UTC и передаваться как ISO 8601 с суффиксом
`Z`. Почасовые строки должны начинаться ровно с начала часа, идти в
хронологическом порядке и не содержать дубликатов. Сетка ядра — один час.
`duration_minutes` может быть не кратен 60: последний час тарифицируется
пропорционально, а его фактическое количество минут передается в
`HourCost.minutes`. Ядро не читает БД и не вызывает внешние API.

Дополнительные правила подготовки входа и фильтрации ЦОД:

- **Непрерывная почасовая сетка (`DatacenterInput.hours`):** API обязан
  передать непрерывный ряд часов UTC без пропусков для каждого допустимого ЦОД:
  часы за горизонтом известных цен и пропуски длиннее 1 часа после DQ
  ([ADR-003](../adr/ADR-003-dq-gate.md)) заполняются оценочной 21-дневной
  медианой (`price_is_estimated=True`). Если для какого-то ЦОД невозможно
  оценить даже fallback-цену для нужного часа, API передаёт для него
  `hours=[]`.
- **Фильтрация по мощности (`max_power_kw`):** API отбрасывает неактивные ЦОД
  и площадки с `max_power_kw < required_power_kw` (и возвращает `422`, если в
  `allowed_zones` не осталось ни одного подходящего ЦОД). Для защиты от прямых
  вызовов ядро также игнорирует любой `DatacenterInput` с
  `max_power_kw < required_power_kw`.

## Что возвращает ядро

`EngineResponse` содержит `job_id` и не больше двух рекомендаций. Каждая
рекомендация покрывает поля FR-API-03:

- `target_datacenter`, `recommended_start`, `recommended_end`;
- `estimated_cost_eur`, `baseline_cost_eur`;
- `estimated_savings_eur`, `estimated_savings_percent`;
- `is_fallback`.

Кроме того, ядро возвращает:

- `estimated_energy_kwh` — суммарное энергопотребление выбранного окна в кВт·ч
  (`sum(required_power_kw * pue * minutes / 60)`). Это внутреннее поле стыка
  ядра и API: API сохраняет его в `recommendations.estimated_energy_kwh` в БД и
  не выводит в HTTP-ответ K4;
- `hourly_costs` — стоимость каждого часа выбранного окна для графика Максима:
  цену, температуру, PUE, стоимость часа и признак оценочной цены.

`is_fallback=false` означает подтвержденную рекомендацию: в расчете окна и
базовой стоимости использованы только реальные цены. Она исполняется
клиентом по умолчанию. Поле `baseline_has_estimated_price` явно сообщает,
использовалась ли оценочная цена в baseline; ядро проверяет, что это согласуется
с `is_fallback`.

`is_fallback=true` означает оценочный вариант. Он не запускается автоматически.
Если подтвержденного окна нет, в ответе остается только fallback, а `reason`
имеет значение `no_confirmed_window`. Если базовое окно само задевает часы
без реальной цены, используется причина `baseline_estimated`.

`recommendation_id` на стороне ядра может быть `null` (тип `int | None`):
числовой идентификатор (`BIGSERIAL`) назначает API при сохранении рекомендации
в БД. В HTTP-ответе API должен вернуть уже назначенный идентификатор.

`estimated_savings_percent` может быть `null`, если `baseline_cost_eur == 0`,
потому что процент экономии в этом случае не определен. Стоимости и экономия
могут быть отрицательными при отрицательных спотовых ценах.

Успешный ответ содержит хотя бы одну рекомендацию. Если нет даже оценочных
цен и рассчитать вариант невозможно, ядро возвращает пустой список и
`reason="data_unavailable"`; API преобразует эту ситуацию в HTTP 503.

## Пример

```python
from datetime import datetime, timezone

from services.engine import recommend
from services.engine.contracts import EngineRequest

request = EngineRequest(
    job_id="job-123",
    duration_minutes=120,
    required_power_kw=100.0,
    earliest_start=datetime(2026, 11, 3, 10, tzinfo=timezone.utc),
    deadline=datetime(2026, 11, 4, 10, tzinfo=timezone.utc),
    allowed_zones=["FI"],
    preferred_datacenter_id="FI-HELSINKI-01",
    baseline_start=datetime(2026, 11, 3, 10, tzinfo=timezone.utc),
    datacenters=[
        {
            "datacenter_id": "FI-HELSINKI-01",
            "zone": "FI",
            "base_pue": 1.10,
            "max_power_kw": 500.0,
            "hours": [
                {
                    "timestamp": "2026-11-03T10:00:00Z",
                    "price_eur_per_mwh": 42.5,
                    "temperature_c": 4.0,
                    "price_is_estimated": False,
                },
                {
                    "timestamp": "2026-11-03T11:00:00Z",
                    "price_eur_per_mwh": 39.0,
                    "temperature_c": 4.5,
                    "price_is_estimated": False,
                },
            ],
        }
    ],
)

response = recommend(request)
```

Для отсутствия подтвержденного окна API проверяет
`response.reason == "no_confirmed_window"` и не пытается исполнить
рекомендацию с `is_fallback=true`.
