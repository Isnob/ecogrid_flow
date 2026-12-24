"""
Фоновый планировщик регулярного сбора данных.
* Прогноз погоды (почасовой) — загружается заново при старте и далее каждые
  WEATHER_UPDATE_INTERVAL_HOURS часов (по умолчанию 3).
* Цены Day-Ahead (15-минутные) — загружаются при старте и далее по событию: с момента
  публикации (около 13:00 CET) каждые 15 минут, пока не появятся цены на завтра,
  затем до следующей публикации.
"""

import logging
import os
import signal
import time
from datetime import datetime, time as clock, timedelta, timezone
import run_prices
import run_weather

from services.observability import configure_logging

logger = logging.getLogger(__name__)
running = True


def handle_shutdown(signum, frame):
    global running
    logger.info("Получен сигнал остановки ETL")
    running = False


signal.signal(signal.SIGINT, handle_shutdown)
signal.signal(signal.SIGTERM, handle_shutdown)

# Как часто заново загружать прогноз погоды, в часах (сам прогноз почасовой)
WEATHER_UPDATE_INTERVAL_HOURS = int(os.getenv("WEATHER_UPDATE_INTERVAL_HOURS", "3"))

# Результаты аукциона на завтра публикуются около 12:45–13:00 CET
PRICES_PUBLICATION_TIME = clock(13, 0)
# Пока цен на завтра нет, повторяем загрузку цен с таким интервалом
PRICES_RETRY_INTERVAL = timedelta(minutes=15)
# Если к этому времени цен на завтра нет, расчёт на завтра уйдёт в Fallback (DR-01)
PRICES_FALLBACK_DEADLINE = clock(14, 30)


def next_prices_attempt(now: datetime, tomorrow_loaded: bool) -> datetime:
    """
    Время следующей загрузки цен (now — по рыночному времени):
    * цены на завтра уже есть — завтра в момент публикации;
    * ещё не время публикации — сегодня в момент публикации;
    * публикация уже должна была пройти — через PRICES_RETRY_INTERVAL.
    """
    publication_today = datetime.combine(now.date(), PRICES_PUBLICATION_TIME, tzinfo=run_prices.MARKET_TZ)
    if tomorrow_loaded:
        return publication_today + timedelta(days=1)
    if now < publication_today:
        return publication_today
    return now + PRICES_RETRY_INTERVAL


def run_prices_job() -> datetime:
    """Загружает цены (при нехватке истории — с 21-дневным fallback) и возвращает время следующей загрузки."""
    if run_prices.needs_history_backfill():
        logger.info("В БД не хватает 21-дневной истории цен — запускаю дозагрузку для fallback")
        run_prices.run_pipeline(last_days=21)
    else:
        run_prices.run_pipeline()

    missing = run_prices.missing_zones_for_tomorrow()
    now = datetime.now(run_prices.MARKET_TZ)
    if missing and now.time() >= PRICES_FALLBACK_DEADLINE:
        logger.warning("Цен на завтра к %s CET нет по зонам: %s",
                       PRICES_FALLBACK_DEADLINE.strftime("%H:%M"), ", ".join(sorted(missing)))
    return next_prices_attempt(now, not missing)


def main():
    logger.info("Старт планировщика ETL, интервал прогноза %s ч", WEATHER_UPDATE_INTERVAL_HOURS)

    next_weather = time.monotonic()
    next_prices = datetime.now(timezone.utc)

    while running:
        if time.monotonic() >= next_weather:
            try:
                run_weather.run_pipeline()
            except Exception:
                logger.exception("Ошибка в пайплайне погоды")
            next_weather = time.monotonic() + WEATHER_UPDATE_INTERVAL_HOURS * 3600
            logger.info("Следующее обновление прогноза через %s ч", WEATHER_UPDATE_INTERVAL_HOURS)

        if running and datetime.now(timezone.utc) >= next_prices:
            try:
                next_prices = run_prices_job()
            except Exception:
                logger.exception("Ошибка в пайплайне цен")
                next_prices = datetime.now(timezone.utc) + PRICES_RETRY_INTERVAL
            logger.info("Следующая загрузка цен: %s", next_prices.astimezone(run_prices.MARKET_TZ).isoformat())

        # Проверяем расписание короткими шагами для быстрого отклика на остановку контейнера
        time.sleep(5)

    logger.info("Планировщик ETL остановлен")


if __name__ == "__main__":
    configure_logging("etl-worker")
    main()
