#!/usr/bin/env python3
"""Validate the processed datasets that don't depend on the academic year (neighborhoods)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.csv_checks import check_csv_file
from utils.filenames import NEIGHBORHOOD_FILENAME
from utils.paths import NEIGHBORHOOD_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Static CSV Validator"
NEIGHBORHOOD_DIR = NEIGHBORHOOD_DIRS["processed"]
NEIGHBORHOOD_COLUMNS = ("Name", "Location")


def validate_static_csv_data(neighborhood_dir=NEIGHBORHOOD_DIR):
    directory = Path(neighborhood_dir)
    if not directory.is_dir():
        return [f"Required directory does not exist: {directory}"]
    csv_path = directory / NEIGHBORHOOD_FILENAME
    if not csv_path.is_file():
        return [f"Missing required file: {NEIGHBORHOOD_FILENAME} in {directory}"]
    return check_csv_file(csv_path, NEIGHBORHOOD_COLUMNS)


def main():
    errors = validate_static_csv_data()
    if errors:
        report_failure(OPERATION, "; ".join(errors))
        return 1
    report_success(OPERATION, "static datasets passed validation successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
