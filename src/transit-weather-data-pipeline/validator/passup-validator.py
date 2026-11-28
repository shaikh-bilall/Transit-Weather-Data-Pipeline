#!/usr/bin/env python3
"""Validate processed Pass-up CSV files for an academic year."""

import argparse
import csv
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_DIR))

from utils import ACADEMIC_YEAR_MONTH_ABBR as MONTH_ABBR, PASSUP_DIRS  # noqa: E402

PASSUP_DIR = PASSUP_DIRS["processed"]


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


def has_data_row(csv_file):
    """Return whether a CSV has a nonblank row after its header."""
    reader = csv.reader(csv_file)
    header = next(reader, None)
    if header is None:
        return False
    return any(any(value.strip() for value in row) for row in reader)


def validate_passup_data(year, passup_dir=PASSUP_DIR):
    """Return errors for missing or empty processed monthly Pass-up CSV files."""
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
                if not has_data_row(csv_file):
                    errors.append(f"No data rows found in {filename}")
        except (OSError, UnicodeError, csv.Error) as error:
            errors.append(f"Could not read {filename}: {error}")

    return errors


def main(args=None):
    """Validate processed Pass-up data for the requested academic year."""
    config = parse_args(args)
    errors = validate_passup_data(config.year)

    if errors:
        print(
            f"Pass-up validation failed for academic year "
            f"{config.year}-{config.year + 1}:"
        )
        for error in errors:
            print(f"  {error}")
        return 1

    print(
        f"Pass-up validation passed for academic year "
        f"{config.year}-{config.year + 1}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())