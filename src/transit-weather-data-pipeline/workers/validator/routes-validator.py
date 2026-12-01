#!/usr/bin/env python3
"""Validate an academic year's processed GTFS routes.

Each (Route Number, Route Destination) pair is one row, and neither may be empty.
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import academic_year_parser
from utils.csv_checks import has_data_row, validate_csv_header
from utils.filenames import routes_filename
from utils.paths import ROUTES_DIRS
from utils.reporting import report_failure, report_success
from utils.route_destinations import ROUTE_DESTINATION_COLUMN, ROUTE_NUMBER_COLUMN

OPERATION = "Routes Validator"
ROUTES_DIR = ROUTES_DIRS["processed"]
REQUIRED_COLUMNS = (ROUTE_NUMBER_COLUMN, ROUTE_DESTINATION_COLUMN)


def parse_args(args=None):
    parser = academic_year_parser("Validate the GTFS routes of an academic year (Sep-Apr).")
    return parser.parse_args(args)


def read_route_pairs(csv_path):
    """Return (header errors, [(route, destination)] or None)."""
    filename = csv_path.name
    with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.reader(csv_file)
        header = next(reader, None)
        schema_errors = validate_csv_header(header, REQUIRED_COLUMNS)
        if schema_errors:
            return [f"Invalid schema in {filename}: {e}" for e in schema_errors], None
        route_index = header.index(ROUTE_NUMBER_COLUMN)
        destination_index = header.index(ROUTE_DESTINATION_COLUMN)
        rows = list(reader)
    if not has_data_row(rows):
        return [f"No data rows found in {filename}"], None
    return [], [(row[route_index].strip(), row[destination_index].strip()) for row in rows]


def pair_errors(filename, pairs):
    seen = set()
    empty = duplicates = 0
    for pair in pairs:
        if not all(pair):
            empty += 1
        elif pair in seen:
            duplicates += 1
        seen.add(pair)
    errors = []
    if empty:
        errors.append(f"{empty} row(s) in {filename} have an empty route number or destination")
    if duplicates:
        errors.append(f"{duplicates} duplicate route/destination pair(s) in {filename}")
    return errors


def validate_routes_data(year, processed_dir=ROUTES_DIR):
    directory = Path(processed_dir)
    filename = routes_filename(year)
    if not directory.is_dir():
        return [f"Required directory does not exist: {directory}"]
    csv_path = directory / filename
    if not csv_path.is_file():
        return [f"Missing required file: {filename} in {directory}"]
    try:
        errors, pairs = read_route_pairs(csv_path)
    except (OSError, UnicodeError, csv.Error) as error:
        return [f"Could not read {filename}: {error}"]
    return errors if pairs is None else pair_errors(filename, pairs)


def main(args=None):
    year = parse_args(args).year
    errors = validate_routes_data(year)
    period = f"academic year {year}-{year + 1}"
    if errors:
        report_failure(OPERATION, f"{period}: {'; '.join(errors)}")
        return 1
    report_success(OPERATION, f"{period} passed validation successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
