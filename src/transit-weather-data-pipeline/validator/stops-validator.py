#!/usr/bin/env python3
"""Validate the processed GTFS stops of an academic year.

Only data/processed/ is checked: raw and staging files are intermediate and may
have been removed by the unused-data deleter.
"""

import argparse
import csv
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    has_data_row,
    STOPS_DIRS,
    merged_stops_filename,
    report_failure,
    report_success,
    validate_csv_header,
)

STOPS_DIR = STOPS_DIRS["processed"]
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


def validate_stops_data(year, processed_dir=STOPS_DIR):
    """Return errors for the year's missing, empty, or invalid processed stops file."""
    directory = Path(processed_dir)
    filename = merged_stops_filename(year)
    if not directory.is_dir():
        return [f"Required directory does not exist: {directory}"]
    csv_path = directory / filename
    if not csv_path.is_file():
        return [f"Missing required file: {filename} in {directory}"]
    errors = []
    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.reader(csv_file)
            header = next(reader, None)
            for schema_error in validate_csv_header(header, MERGED_COLUMNS, True):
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
