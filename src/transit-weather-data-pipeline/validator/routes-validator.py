#!/usr/bin/env python3
"""Validate the processed GTFS routes of an academic year.

Routes-<Year>.csv must have one row per (Route Number, Route Destination) pair,
and neither may be empty.
"""

import argparse
import csv
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    ROUTES_DIRS,
    has_data_row,
    report_failure,
    report_success,
    routes_filename,
    validate_csv_header,
)

ROUTES_DIR = ROUTES_DIRS["processed"]
ROUTE_NUMBER_COLUMN = "Route Number"
ROUTE_DESTINATION_COLUMN = "Route Destination"
REQUIRED_COLUMNS = (ROUTE_NUMBER_COLUMN, ROUTE_DESTINATION_COLUMN)


def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Validate the GTFS routes of an academic year (Sep-Apr)."
    )
    parser.add_argument(
        "year",
        type=int,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def validate_routes_data(year, processed_dir=ROUTES_DIR):
    """Return errors for the year's missing, empty, or invalid routes file."""
    directory = Path(processed_dir)
    filename = routes_filename(year)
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
            schema_errors = validate_csv_header(header, REQUIRED_COLUMNS)
            errors.extend(f"Invalid schema in {filename}: {e}" for e in schema_errors)
            if schema_errors:
                return errors
            route_index = header.index(ROUTE_NUMBER_COLUMN)
            destination_index = header.index(ROUTE_DESTINATION_COLUMN)
            rows = list(reader)
    except (OSError, UnicodeError, csv.Error) as error:
        return [f"Could not read {filename}: {error}"]

    if not has_data_row(rows):
        return [f"No data rows found in {filename}"]
    seen = set()
    empty = duplicates = 0
    for row in rows:
        pair = (row[route_index].strip(), row[destination_index].strip())
        if not all(pair):
            empty += 1
        elif pair in seen:
            duplicates += 1
        seen.add(pair)
    if empty:
        errors.append(f"{empty} row(s) in {filename} have an empty route number or destination")
    if duplicates:
        errors.append(f"{duplicates} duplicate route/destination pair(s) in {filename}")
    return errors


def main(args=None):
    """Validate the routes of the requested academic year."""
    config = parse_args(args)
    errors = validate_routes_data(config.year)
    period = f"academic year {config.year}-{config.year + 1}"

    if errors:
        report_failure("Routes Validator", f"{period}: {'; '.join(errors)}")
        return 1

    report_success("Routes Validator", f"{period} passed validation successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
