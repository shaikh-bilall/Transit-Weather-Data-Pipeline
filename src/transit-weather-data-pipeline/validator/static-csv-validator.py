#!/usr/bin/env python3
"""Validate the staged and processed static CSV files."""

import csv
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    NEIGHBORHOOD_DIRS,
    NEIGHBORHOOD_FILENAME,
    ROUTES_DIRS,
    STOPS_DIRS,
    report_failure,
    report_success,
    validate_csv_header,
)

STOPS_DIR = STOPS_DIRS["processed"]
STAGING_STOPS_DIR = STOPS_DIRS["staging"]
ROUTES_DIR = ROUTES_DIRS["processed"]
NEIGHBORHOOD_DIR = NEIGHBORHOOD_DIRS["processed"]
REQUIRED_FILES = (
    (STAGING_STOPS_DIR, "Stops.csv"),
    (ROUTES_DIR, "Routes.csv"),
    (NEIGHBORHOOD_DIR, NEIGHBORHOOD_FILENAME),
    (STOPS_DIR, "Stops-With-Neighborhoods.csv"),
)
CSV_SCHEMAS = {
    "Stops.csv": (
        ("Stop Number", "Stop Name", "Latitude", "Longitude"),
        False,
    ),
    "Routes.csv": (("Route ID", "Route Short Name", "Route Type"), False),
    NEIGHBORHOOD_FILENAME: (("Name", "Location"), False),
    "Stops-With-Neighborhoods.csv": (
        (
            "Stop Number",
            "Stop Name",
            "Neighborhood Name",
            "Longitude",
            "Latitude",
        ),
        True,
    ),
}


def has_data_row(rows):
    """Return whether a CSV has a nonblank data row."""
    return any(any(value.strip() for value in row) for row in rows)


def validate_static_csv_data(
    stops_dir=STOPS_DIR,
    neighborhood_dir=NEIGHBORHOOD_DIR,
    routes_dir=ROUTES_DIR,
    staging_stops_dir=STAGING_STOPS_DIR,
):
    """Return errors for missing, empty, or invalid static CSV files."""
    directories = {
        STOPS_DIR: Path(stops_dir),
        STAGING_STOPS_DIR: Path(staging_stops_dir),
        ROUTES_DIR: Path(routes_dir),
        NEIGHBORHOOD_DIR: Path(neighborhood_dir),
    }
    errors = []

    for directory in directories.values():
        if not directory.is_dir():
            errors.append(f"Required directory does not exist: {directory}")

    for required_dir, filename in REQUIRED_FILES:
        directory = directories[required_dir]
        if not directory.is_dir():
            continue
        csv_path = directory / filename
        if not csv_path.is_file():
            errors.append(f"Missing required file: {filename} in {directory}")
            continue

        try:
            with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
                reader = csv.reader(csv_file)
                header = next(reader, None)
                expected_columns, exact = CSV_SCHEMAS[filename]
                for schema_error in validate_csv_header(
                    header, expected_columns, exact
                ):
                    errors.append(f"Invalid schema in {filename}: {schema_error}")
                if not has_data_row(reader):
                    errors.append(f"No data rows found in {filename}")
        except (OSError, UnicodeError, csv.Error) as error:
            errors.append(f"Could not read {filename}: {error}")

    return errors


def main():
    """Validate the staged and processed static CSV files."""
    errors = validate_static_csv_data()

    if errors:
        report_failure("Static CSV Validator", "; ".join(errors))
        return 1

    report_success(
        "Static CSV Validator",
        "static datasets passed validation successfully.",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())