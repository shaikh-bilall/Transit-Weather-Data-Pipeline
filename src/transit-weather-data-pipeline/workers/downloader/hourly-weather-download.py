"""Download one month of Environment Canada hourly weather."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import check_recorded_year
from utils.filenames import HOURLY_WEATHER_SOURCE_PATTERN, hourly_weather_source_glob
from utils.files import matching_files
from utils.paths import WEATHER_HOURLY_DIRS
from utils.reporting import describe_status, report_failure, report_success
from utils.weather_download import (
    DEFAULT_STATION_ID,
    HOURLY_TIMEFRAME,
    add_station_argument,
    check_station_id,
    download_url,
)
from utils.weather_download import download_csv as download_weather_csv

OPERATION = "Hourly Weather Downloader"
DATA_DIR = WEATHER_HOURLY_DIRS["raw"]


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Download Environment Canada hourly weather data for one month."
    )
    parser.add_argument("--year", type=int, required=True, help="Year of the data to download (e.g., 2023)")
    parser.add_argument("--month", type=int, required=True, help="Month of the data to download (1-12)")
    add_station_argument(parser)
    parsed = parser.parse_args(args)
    check_recorded_year(parser, parsed.year)
    if not 1 <= parsed.month <= 12:
        parser.error(f"Month must be between 1 and 12, got {parsed.month}.")
    check_station_id(parser, parsed.station_id)
    return parsed


def get_download_url(year, month, station_id=DEFAULT_STATION_ID):
    return download_url(year, month, station_id, HOURLY_TIMEFRAME)


def download_csv(url, dest_dir=DATA_DIR):
    return download_weather_csv(url, dest_dir, HOURLY_WEATHER_SOURCE_PATTERN, "hourly")


def download_month(year, month, station_id, dest_dir):
    existing = matching_files(dest_dir, hourly_weather_source_glob(year, month))
    if existing:
        return existing[0], "skipped"
    return download_csv(get_download_url(year, month, station_id), dest_dir)


def main(args=None):
    config = parse_args(args)
    try:
        destination, status = download_month(
            config.year, config.month, config.station_id, Path(DATA_DIR)
        )
    except (OSError, RuntimeError, ValueError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, describe_status(destination, status))


if __name__ == "__main__":
    main()
