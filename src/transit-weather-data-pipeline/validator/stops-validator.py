#!/usr/bin/env python3
"""Validate the staged and processed GTFS stops of an academic year."""

import argparse
import csv
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    STOPS_DIRS,
    merged_stops_filename,
    report_failure,
    report_success,
    stops_filename,
    validate_csv_header,
)

STAGING_STOPS_DIR = STOPS_DIRS["staging"]
STOPS_DIR = STOPS_DIRS["processed"]
STAGED_COLUMNS = ("Stop Number", "Stop Name", "Latitude", "Longitude")
MERGED_COLUMNS = (
    "Stop Number",
    "Stop Name",
    "Neighborhood Name",
    "Longitude",
    "Latitude",
)


def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Validate the GTFS stops of an academic year (Sep-Apr)."
    )
    parser.add_argument(
        "year",
        type=int,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def has_data_row(rows):
    """Return whether a CSV has a nonblank data row."""
    return any(any(value.strip() for value in row) for row in rows)


def validate_stops_data(year, staging_dir=STAGING_STOPS_DIR, processed_dir=STOPS_DIR):
    """Return errors for the year's missing, empty, or invalid stops files."""
    errors = []
    for directory, filename, columns, exact in (
        (Path(staging_dir), stops_filename(year), STAGED_COLUMNS, False),
        (Path(processed_dir), merged_stops_filename(year), MERGED_COLUMNS, True),
    ):
        if not directory.is_dir():
            errors.append(f"Required directory does not exist: {directory}")
            continue
        csv_path = directory / filename
        if not csv_path.is_file():
            errors.append(f"Missing required file: {filename} in {directory}")
            continue
        try:
            with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
                reader = csv.reader(csv_file)
                header = next(reader, None)
                for schema_error in validate_csv_header(header, columns, exact):
                    errors.append(f"Invalid schema in {filename}: {schema_error}")
                if not has_data_row(reader):
                    errors.append(f"No data rows found in {filename}")
        except (OSError, UnicodeError, csv.Error) as error:
            errors.append(f"Could not read {filename}: {error}")
    return errors


def main(args=None):
    """Validate the stops of the requested academic year."""
    config = parse_args(args)
    errors = validate_stops_data(config.year)
    period = f"academic year {config.year}-{config.year + 1}"

    if errors:
        report_failure("Stops Validator", f"{period}: {'; '.join(errors)}")
        return 1

    report_success("Stops Validator", f"{period} passed validation successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
