"""
Оркестратор разовой/пакетной загрузки исторического метеоархива для активных ЦОД.
Используется для начального бэкфилла (Backfill) и подготовки данных для EDA и бэктеста.
"""

import argparse
import logging
import os
from datetime import datetime
from collectors.open_meteo_historical import fetch_historical_weather
from db import get_connection, get_active_datacenters, save_historical_weather
from services.observability import configure_logging, log_operation

logger = logging.getLogger(__name__)


@log_operation()
def run_pipeline(start_date: str, end_date: str):
    logger.info("Загрузка архива погоды за %s — %s", start_date, end_date)

    with get_connection() as conn:
        datacenters = get_active_datacenters(conn)
        if not datacenters:
            logger.warning("Нет активных площадок в таблице datacenters")
            return

        logger.info("Найдено активных ЦОД: %s", len(datacenters))

        total_saved = 0
        for dc_id, lat, lon in datacenters:
            logger.info("Запрос архива для %s", dc_id)
            try:
                t0 = datetime.now()
                records = fetch_historical_weather(
                    float(lat),
                    float(lon),
                    start_date=start_date,
                    end_date=end_date,
                )
                fetch_time = (datetime.now() - t0).total_seconds()
                logger.info("Нормализовано %s записей за %.2f сек.", len(records), fetch_time)

                count = save_historical_weather(conn, dc_id, records)
                logger.info("ЦОД %s: сохранено %s строк архива", dc_id, count)
                total_saved += count
            except Exception as e:
                logger.error("Ошибка обработки %s: %s", dc_id, e)

    logger.info("Загрузка архива завершена, сохранено строк: %s", total_saved)


def main():
    parser = argparse.ArgumentParser(description="ETL загрузка исторического метеоархива Open-Meteo.")
    parser.add_argument(
        "--start-date",
        type=str,
        default=os.getenv("START_DATE", "2023-10-01"),
        help="Начальная дата в формате YYYY-MM-DD (по умолчанию 2023-10-01)",
    )
    parser.add_argument(
        "--end-date",
        type=str,
        default=os.getenv("END_DATE", "2026-10-23"),
        help="Конечная дата в формате YYYY-MM-DD (по умолчанию 2026-10-23)",
    )

    args = parser.parse_args()
    run_pipeline(args.start_date, args.end_date)


if __name__ == "__main__":
    configure_logging("etl-worker")
    main()
