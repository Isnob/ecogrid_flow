"""PostgreSQL reads and hourly inputs for the K3 engine."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import TypeAlias

from psycopg import Connection

from services.engine.contracts import DatacenterInput, EngineRequest, HourInput

from .schemas import ErrorDetail, RecommendationRequest

HOUR = timedelta(hours=1)
Price: TypeAlias = tuple[float, bool]


class InvalidRequest(Exception):
    def __init__(self, field: str, message: str) -> None:
        self.detail = ErrorDetail(field=field, message=message)
        super().__init__(message)


def floor_hour(timestamp: datetime) -> datetime:
    return timestamp.replace(minute=0, second=0, microsecond=0)


def ceil_hour(timestamp: datetime) -> datetime:
    start = floor_hour(timestamp)
    return start if start == timestamp else start + HOUR


def _fallback_prices(
    conn: Connection, zones: list[str], archive_end: datetime
) -> dict[tuple[str, int], float]:
    archive_start = archive_end - min(
        timedelta(days=21), archive_end - datetime.min.replace(tzinfo=timezone.utc)
    )
    rows = conn.execute(
        """
        SELECT bidding_zone, EXTRACT(HOUR FROM hour_start AT TIME ZONE 'UTC') AS utc_hour,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY price)
        FROM v_entsoe_prices_hourly
        WHERE bidding_zone = ANY(%s) AND hour_start >= %s AND hour_start < %s
          AND NOT is_estimated
        GROUP BY bidding_zone, utc_hour
        """,
        (zones, archive_start, archive_end),
    )
    return {(zone, int(hour)): median for zone, hour, median in rows}


def _hourly_prices(
    conn: Connection, zone_starts: dict[str, datetime], deadline: datetime,
    received_at: datetime,
) -> dict[str, list[tuple[datetime, Price]]]:
    prices = defaultdict(dict)
    for zone, hour, price, estimated in conn.execute(
        """
        SELECT bidding_zone, hour_start, price, is_estimated
        FROM v_entsoe_prices_hourly
        WHERE bidding_zone = ANY(%s) AND hour_start >= %s AND hour_start < %s
        """,
        (list(zone_starts), min(zone_starts.values()), deadline),
    ):
        if hour >= zone_starts[zone]:
            prices[zone][hour] = float(price), estimated

    hour_counts = {
        zone: -((start - deadline) // HOUR) for zone, start in zone_starts.items()
    }
    incomplete_zones = [
        zone for zone, count in hour_counts.items() if len(prices[zone]) < count
    ]
    archive_end = min(min(zone_starts.values()), floor_hour(received_at))
    medians = _fallback_prices(conn, incomplete_zones, archive_end) if incomplete_zones else {}

    result = {}
    for zone, start in zone_starts.items():
        series = []
        for index in range(hour_counts[zone]):
            hour = start + index * HOUR
            price = prices[zone].get(hour)
            if price is None:
                median = medians.get((zone, hour.hour))
                if median is None:
                    series = []
                    break
                price = median, True
            series.append((hour, price))
        result[zone] = series
    return result


def load_engine_request(
    conn: Connection, request: RecommendationRequest, received_at: datetime
) -> EngineRequest:
    known_zones = {
        zone for (zone,) in conn.execute(
            "SELECT DISTINCT bidding_zone FROM datacenters WHERE bidding_zone = ANY(%s)",
            (request.allowed_zones,),
        )
    }
    for zone in request.allowed_zones:
        if zone not in known_zones:
            raise InvalidRequest("allowed_zones", f"Unknown bidding zone: {zone}")

    datacenters = conn.execute(
        """
        SELECT datacenter_id, bidding_zone, base_pue, max_power_kw
        FROM datacenters
        WHERE bidding_zone = ANY(%s) AND is_active = TRUE AND max_power_kw >= %s
        ORDER BY datacenter_id COLLATE "C"
        """,
        (request.allowed_zones, request.required_power_kw),
    ).fetchall()
    if not datacenters:
        raise InvalidRequest(
            "required_power_kw", "No active datacenter in the allowed zones has enough power"
        )

    datacenter_ids = [datacenter[0] for datacenter in datacenters]
    preferred = request.preferred_datacenter_id
    if preferred is None:
        preferred = next(
            (dc_id for dc_id, zone, *_ in datacenters if zone == request.allowed_zones[0]),
            None,
        )
        if preferred is None:
            raise InvalidRequest("allowed_zones", "No eligible baseline datacenter in the first zone")
    elif preferred not in datacenter_ids:
        raise InvalidRequest(
            "preferred_datacenter_id", "Baseline datacenter must be active, allowed and have enough power"
        )

    # A fractional baseline can touch the hour before the first candidate.
    first_candidate = ceil_hour(request.earliest_start)
    start = min(floor_hour(request.baseline_start), first_candidate)
    zone_by_datacenter = {dc_id: zone for dc_id, zone, *_ in datacenters}
    zone_starts = dict.fromkeys(zone_by_datacenter.values(), first_candidate)
    zone_starts[zone_by_datacenter[preferred]] = start
    prices = _hourly_prices(conn, zone_starts, request.deadline, received_at)
    weather = {
        (dc_id, hour): float(temperature)
        for dc_id, hour, temperature in conn.execute(
            """
            SELECT datacenter_id, forecast_time, temperature_2m
            FROM open_meteo_forecast
            WHERE datacenter_id = ANY(%s) AND forecast_time >= %s AND forecast_time < %s
              AND temperature_2m IS NOT NULL
            """,
            (datacenter_ids, start, request.deadline),
        )
    }

    candidates = []
    for dc_id, zone, base_pue, max_power_kw in datacenters:
        hours = [
            HourInput(
                timestamp=hour,
                price_eur_per_mwh=price,
                price_is_estimated=estimated,
                temperature_c=weather.get((dc_id, hour)),
            )
            for hour, (price, estimated) in prices[zone]
            if dc_id == preferred or hour >= first_candidate
        ]
        candidates.append(
            DatacenterInput(
                datacenter_id=dc_id, zone=zone, base_pue=base_pue,
                max_power_kw=max_power_kw, hours=hours,
            )
        )

    return EngineRequest(
        job_id=request.job_id,
        duration_minutes=request.duration_minutes,
        required_power_kw=request.required_power_kw,
        earliest_start=request.earliest_start,
        deadline=request.deadline,
        allowed_zones=request.allowed_zones,
        datacenters=candidates,
        preferred_datacenter_id=preferred,
        baseline_start=request.baseline_start,
    )
