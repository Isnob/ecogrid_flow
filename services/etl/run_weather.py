"""
Оркестратор ETL-пайплайна сбора метеопрогнозов для активных дата-центров.
"""

import logging

from collectors.open_meteo import fetch_weather_forecast
from db import get_connection, get_active_datacenters
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from psycopg.types.json import Jsonb
from services.observability import configure_logging, log_operation

logger = logging.getLogger(__name__)


def number(value, low, high):
    if value is None or isinstance(value, bool):
        return False
    try:
        value = Decimal(str(value))
        return value.is_finite() and low <= value <= high
    except (InvalidOperation, ValueError, TypeError):
        return False


def aware(value):
    return isinstance(value, datetime) and value.utcoffset() is not None


def weather_errors(row):
    if not isinstance(row, (tuple, list)) or len(row) != 6:
        return ["invalid_row_shape"]
    errors = []
    if not aware(row[0]) or row[0].minute or row[0].second or row[0].microsecond:
        errors.append("invalid_timestamp")
    if not number(row[1], -50, 50):
        errors.append("temperature_out_of_range")
    if not number(row[2], 0, 100):
        errors.append("humidity_out_of_range")
    # Optional columns must also fit PostgreSQL NUMERIC; null is allowed.
    for value, bound in zip(row[3:], (999.99, 999.99, 99999.99)):
        if value is not None and not number(value, -bound, bound):
            errors.append("invalid_optional_numeric")
    return errors


def event(reason, payload):
    return {"reason": reason, "payload": payload}


def validate(records, validator, key):
    good, events = {}, []
    for row in records:
        errors = validator(row)
        if errors:
            events.append(event(",".join(errors), row))
        elif key(row) in good:
            events.append(event("duplicate_interval", row))
        else:
            good[key(row)] = tuple(row)
    return list(good.values()), events


def grid(start, end, step):
    while start < end:
        yield start
        start += step


def prepare_weather(records, start, end):
    """Fill bounded one-hour gaps from original endpoints."""
    valid, events = validate(records, weather_errors, lambda r: r[0])
    originals = {r[0]: r for r in valid}
    result = [r + (None,) for r in valid]
    slots = list(grid(start, end, timedelta(hours=1)))
    i = 0
    while i < len(slots):
        if slots[i] in originals:
            i += 1
            continue
        first = i
        while i < len(slots) and slots[i] not in originals:
            i += 1
        left = originals.get(slots[first - 1]) if first else None
        right = originals.get(slots[i]) if i < len(slots) else None
        gap = slots[first:i]
        fill = left is not None and right is not None and len(gap) <= 1
        values = [((Decimal(str(a)) + Decimal(str(b))) / 2).quantize(Decimal("0.01")) if a is not None and b is not None else None for a, b in zip(left[1:], right[1:])] if fill else None
        for stamp in gap:
            if fill:
                result.append((stamp, *values, "boundary_mean"))
                events.append(event("gap_filled_boundary_mean", {"time": stamp}))
            else:
                events.append(event("gap_unfilled", {"time": stamp}))
    return result, events


def json_safe(value):
    # JSONB rejects NaN/Infinity: retain these original values as strings.
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (datetime, Decimal)):
        return str(value)
    if isinstance(value, float) and (value != value or abs(value) == float("inf")):
        return str(value)
    return value


def write_events(cur, source, entity, events):
    batch_id = uuid4()
    cur.executemany(
        """INSERT INTO etl_dq_log (batch_id, source, entity_id, reason, payload)
           VALUES (%s, %s, %s, %s, %s)""",
        [(batch_id, source, entity, e["reason"], Jsonb(json_safe(e["payload"]))) for e in events],
    )


def save_checked_weather(conn, dc_id, records, start, end):
    rows, events = prepare_weather(records, start, end)
    if not records:
        events.append({"reason": "empty_forecast", "payload": []})
    with conn.transaction(), conn.cursor() as cur:
        write_events(cur, "weather", dc_id, events)
        cur.executemany(
            """INSERT INTO open_meteo_forecast
               (datacenter_id, forecast_time, temperature_2m, relative_humidity_2m,
                cloud_cover, wind_speed_10m, shortwave_radiation, imputation_method)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (datacenter_id, forecast_time) DO UPDATE SET
                 temperature_2m = EXCLUDED.temperature_2m,
                 relative_humidity_2m = EXCLUDED.relative_humidity_2m,
                 cloud_cover = EXCLUDED.cloud_cover, wind_speed_10m = EXCLUDED.wind_speed_10m,
                 shortwave_radiation = EXCLUDED.shortwave_radiation,
                 imputation_method = EXCLUDED.imputation_method, retrieved_at = NOW()
               WHERE EXCLUDED.imputation_method IS NULL
                  OR open_meteo_forecast.imputation_method IS NOT NULL""",
            [(dc_id,) + r for r in rows],
        )
    return len(rows), len(events)


@log_operation()
def run_pipeline():
    logger.info("Загрузка прогноза погоды")

    with get_connection() as conn:
        # 1. Получаем список активных дата-центров
        datacenters = get_active_datacenters(conn)
        if not datacenters:
            logger.warning("Нет активных площадок в таблице datacenters")
            return

        logger.info("Найдено активных ЦОД для опроса: %s", len(datacenters))

        # 2. Опрашиваем каждый ЦОД
        for dc_id, lat, lon in datacenters:
            logger.info("Запрос прогноза для %s", dc_id)
            try:
                # Клиент сам скачивает и возвращает готовые нормализованные данные
                forecast_records = fetch_weather_forecast(float(lat), float(lon), forecast_days=16)

                # Сохраняем в БД
                start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
                count, issues = save_checked_weather(conn, dc_id, forecast_records, start, start + timedelta(days=16))
                logger.info("ЦОД %s: сохранено %s точек прогноза, событий DQ: %s", dc_id, count, issues)

            except Exception as e:
                # Ошибка одного ЦОД не ломает сбор для остальных
                logger.error("Ошибка обработки %s: %s", dc_id, e)

    logger.info("Загрузка прогноза завершена")


if __name__ == "__main__":
    configure_logging("etl-worker")
    run_pipeline()
