#!/usr/bin/env python3
"""Validate an academic year's processed weather files."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import academic_year_parser
from utils.csv_checks import check_monthly_csv_files
from utils.filenames import merged_weather_filename
from utils.months import academic_year_months
from utils.paths import WEATHER_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Weather Validator"
WEATHER_DIR = WEATHER_DIRS["processed"]
EXPECTED_COLUMNS = (
    "Station Longitude",
    "Station Latitude",
    "Station Name",
    "Station Climate ID",
    "Date",
    "Time (LST)",
    "Temperature (Celsius)",
    "Precipitation (mm)",
    "Wind Chill",
    "Snow On Ground (cm)",
)


def parse_args(args=None):
    parser = academic_year_parser("Validate processed Weather data for an academic year (Sep-Apr).")
    return parser.parse_args(args)


def validate_weather_data(year, weather_dir=WEATHER_DIR):
    weather_dir = Path(weather_dir)
    if not weather_dir.is_dir():
        return [f"Required Weather directory does not exist: {weather_dir}"]
    return check_monthly_csv_files(
        weather_dir, academic_year_months(year), merged_weather_filename, EXPECTED_COLUMNS, exact=True
    )


def main(args=None):
    year = parse_args(args).year
    errors = validate_weather_data(year)
    period = f"academic year {year}-{year + 1}"
    if errors:
        report_failure(OPERATION, f"{period}: {'; '.join(errors)}")
        return 1
    report_success(OPERATION, f"{period} passed validation successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
