#!/usr/bin/env python3
"""Validate processed Transit CSV files for an academic year."""

import argparse
import csv
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TRANSIT_DIR = PROJECT_ROOT / "data" / "processed" / "transit"
MONTH_NAMES = {
    1: "January",
    2: "February",
    3: "March",
    4: "April",
    5: "May",
    6: "June",
    7: "July",
    8: "August",
    9: "September",
    10: "October",
    11: "November",
    12: "December",
}


def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Validate processed Transit data for an academic year (Sep-Apr)."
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


def validate_transit_data(year, transit_dir=TRANSIT_DIR):
    """Return validation errors for the eight processed monthly CSV files."""
    transit_dir = Path(transit_dir)
    if not transit_dir.is_dir():
        return [f"Required Transit directory does not exist: {transit_dir}"]

    errors = []
    for file_year, month in get_academic_year_months(year):
        filename = f"Transit-{MONTH_NAMES[month]}-{file_year}.csv"
        csv_path = transit_dir / filename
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
    """Validate the processed Transit data for the requested academic year."""
    config = parse_args(args)
    errors = validate_transit_data(config.year)

    if errors:
        print(
            f"Transit validation failed for academic year "
            f"{config.year}-{config.year + 1}:"
        )
        for error in errors:
            print(f"  {error}")
        return 1

    print(
        f"Transit validation passed for academic year "
        f"{config.year}-{config.year + 1}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())