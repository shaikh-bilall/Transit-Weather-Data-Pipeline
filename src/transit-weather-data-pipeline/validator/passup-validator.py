#!/usr/bin/env python3
"""Validate processed Pass-up CSV files for an academic year."""

import argparse
import csv
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    ACADEMIC_YEAR_MONTH_ABBR as MONTH_ABBR,
    PASSUP_DIRS,
    report_failure,
    report_success,
    validate_csv_header,
)

PASSUP_DIR = PASSUP_DIRS["processed"]
REQUIRED_COLUMNS = (
    "Pass-Up ID",
    "Date",
    "Time",
    "Route Number",
    "Route Destination",
    "Longitude",
    "Latitude",
    "Neighborhood Name",
)


def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Validate processed Pass-up data for an academic year (Sep-Apr)."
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


def validate_passup_data(year, passup_dir=PASSUP_DIR):
    """Return errors for missing, empty, or invalid monthly Pass-up CSV files."""
    passup_dir = Path(passup_dir)
    if not passup_dir.is_dir():
        return [f"Required Pass-up directory does not exist: {passup_dir}"]

    errors = []
    for file_year, month in get_academic_year_months(year):
        filename = (
            f"PassUp-{MONTH_ABBR[month]}-{file_year}-by-Neighborhood.csv"
        )
        csv_path = passup_dir / filename
        if not csv_path.is_file():
            errors.append(f"Missing required file: {filename}")
            continue

        try:
            with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
                reader = csv.reader(csv_file)
                header = next(reader, None)
                for schema_error in validate_csv_header(header, REQUIRED_COLUMNS):
                    errors.append(f"Invalid schema in {filename}: {schema_error}")
                if not has_data_row(reader):
                    errors.append(f"No data rows found in {filename}")
        except (OSError, UnicodeError, csv.Error) as error:
            errors.append(f"Could not read {filename}: {error}")

    return errors


def main(args=None):
    """Validate processed Pass-up data for the requested academic year."""
    config = parse_args(args)
    errors = validate_passup_data(config.year)

    if errors:
        report_failure(
            "Pass-up Validator",
            f"academic year {config.year}-{config.year + 1}: "
            f"{'; '.join(errors)}",
        )
        return 1

    report_success(
        "Pass-up Validator",
        f"academic year {config.year}-{config.year + 1} passed validation successfully.",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())