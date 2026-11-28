#!/usr/bin/env python3
"""Validate processed Weather CSV files for an academic year."""

import argparse
import csv
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
WEATHER_DIR = PROJECT_ROOT / "data" / "processed" / "weather"
MONTH_ABBR = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dec",
}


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


def has_data_row(csv_file):
    """Return whether a CSV has a nonblank row after its header."""
    reader = csv.reader(csv_file)
    header = next(reader, None)
    if header is None:
        return False
    return any(any(value.strip() for value in row) for row in reader)


def validate_weather_data(year, weather_dir=WEATHER_DIR):
    """Return validation errors for the eight processed monthly CSV files."""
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
                if not has_data_row(csv_file):
                    errors.append(f"No data rows found in {filename}")
        except (OSError, UnicodeError, csv.Error) as error:
            errors.append(f"Could not read {filename}: {error}")

    return errors


def main(args=None):
    """Validate processed Weather data for the requested academic year."""
    config = parse_args(args)
    errors = validate_weather_data(config.year)

    if errors:
        print(
            f"Weather validation failed for academic year "
            f"{config.year}-{config.year + 1}:"
        )
        for error in errors:
            print(f"  {error}")
        return 1

    print(
        f"Weather validation passed for academic year "
        f"{config.year}-{config.year + 1}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())