"""Download one calendar year of Environment Canada daily weather."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import check_recorded_year
from utils.filenames import DAILY_WEATHER_SOURCE_PATTERN, daily_weather_source_glob
from utils.files import matching_files
from utils.paths import WEATHER_DAILY_DIRS
from utils.reporting import describe_status, report_failure, report_success
from utils.weather_download import (
    DAILY_TIMEFRAME,
    DEFAULT_STATION_ID,
    add_station_argument,
    check_station_id,
    download_url,
)
from utils.weather_download import download_csv as download_weather_csv

OPERATION = "Daily Weather Downloader"
DATA_DIR = WEATHER_DAILY_DIRS["raw"]


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Download Environment Canada daily weather data for one year."
    )
    parser.add_argument("--year", type=int, required=True, help="Year of the data to download (e.g., 2023)")
    add_station_argument(parser)
    parsed = parser.parse_args(args)
    check_recorded_year(parser, parsed.year)
    check_station_id(parser, parsed.station_id)
    return parsed


def get_download_url(year, station_id=DEFAULT_STATION_ID):
    return download_url(year, 1, station_id, DAILY_TIMEFRAME)


def download_csv(url, dest_dir=DATA_DIR):
    return download_weather_csv(url, dest_dir, DAILY_WEATHER_SOURCE_PATTERN, "daily")


def download_year(year, station_id, dest_dir):
    existing = matching_files(dest_dir, daily_weather_source_glob(year))
    if existing:
        return existing[0], "skipped"
    return download_csv(get_download_url(year, station_id), dest_dir)


def main(args=None):
    config = parse_args(args)
    try:
        destination, status = download_year(config.year, config.station_id, Path(DATA_DIR))
    except (OSError, RuntimeError, ValueError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, describe_status(destination, status))


if __name__ == "__main__":
    main()
