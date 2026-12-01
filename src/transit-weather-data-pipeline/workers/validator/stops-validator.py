#!/usr/bin/env python3
"""Validate an academic year's processed GTFS stops.

Only data/processed/ is checked: raw and staging files may already have been deleted.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import academic_year_parser
from utils.csv_checks import check_csv_file
from utils.filenames import merged_stops_filename
from utils.paths import STOPS_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Stops Validator"
STOPS_DIR = STOPS_DIRS["processed"]
MERGED_COLUMNS = (
    "Stop Number",
    "Stop Name",
    "Neighborhood Name",
    "Longitude",
    "Latitude",
)


def parse_args(args=None):
    parser = academic_year_parser("Validate the GTFS stops of an academic year (Sep-Apr).")
    return parser.parse_args(args)


def validate_stops_data(year, processed_dir=STOPS_DIR):
    directory = Path(processed_dir)
    filename = merged_stops_filename(year)
    if not directory.is_dir():
        return [f"Required directory does not exist: {directory}"]
    csv_path = directory / filename
    if not csv_path.is_file():
        return [f"Missing required file: {filename} in {directory}"]
    return check_csv_file(csv_path, MERGED_COLUMNS, exact=True)


def main(args=None):
    year = parse_args(args).year
    errors = validate_stops_data(year)
    period = f"academic year {year}-{year + 1}"
    if errors:
        report_failure(OPERATION, f"{period}: {'; '.join(errors)}")
        return 1
    report_success(OPERATION, f"{period} passed validation successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
