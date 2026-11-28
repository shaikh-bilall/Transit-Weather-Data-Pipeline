#!/usr/bin/env python3
"""Validate processed Weather CSV files for an academic year."""

import argparse
import csv
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    ACADEMIC_YEAR_MONTH_ABBR as MONTH_ABBR,
    WEATHER_DIRS,
    report_failure,
    report_success,
    validate_csv_header,
)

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
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Validate processed Weather data for an academic year (Sep-Apr)."
    )
    parser.add_argument(
        "year",
        type=int,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def get_academic_year_months(year):
    """Return (year, month) pairs from September through the following April."""
    return [(year, month) for month in range(9, 13)] + [
        (year + 1, month) for month in range(1, 5)
    ]


def has_data_row(rows):
    """Return whether a CSV has a nonblank data row."""
    return any(any(value.strip() for value in row) for row in rows)


def validate_weather_data(year, weather_dir=WEATHER_DIR):
    """Return errors for missing, empty, or invalid monthly Weather CSV files."""
    weather_dir = Path(weather_dir)
    if not weather_dir.is_dir():
        return [f"Required Weather directory does not exist: {weather_dir}"]

    errors = []
    for file_year, month in get_academic_year_months(year):
        filename = (
            f"Hourly-Weather-{MONTH_ABBR[month]}-{file_year}-With-Snow.csv"
        )
        csv_path = weather_dir / filename
        if not csv_path.is_file():
            errors.append(f"Missing required file: {filename}")
            continue

        try:
            with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
                reader = csv.reader(csv_file)
                header = next(reader, None)
                for schema_error in validate_csv_header(
                    header, EXPECTED_COLUMNS, exact=True
                ):
                    errors.append(f"Invalid schema in {filename}: {schema_error}")
                if not has_data_row(reader):
                    errors.append(f"No data rows found in {filename}")
        except (OSError, UnicodeError, csv.Error) as error:
            errors.append(f"Could not read {filename}: {error}")

    return errors


def main(args=None):
    """Validate processed Weather data for the requested academic year."""
    config = parse_args(args)
    errors = validate_weather_data(config.year)

    if errors:
        report_failure(
            "Weather Validator",
            f"academic year {config.year}-{config.year + 1}: "
            f"{'; '.join(errors)}",
        )
        return 1

    report_success(
        "Weather Validator",
        f"academic year {config.year}-{config.year + 1} passed validation successfully.",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())