#!/usr/bin/env python3
"""Validate an academic year's processed transit files."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import academic_year_parser
from utils.csv_checks import check_monthly_csv_files
from utils.filenames import transit_filename
from utils.months import academic_year_label, academic_year_months
from utils.paths import TRANSIT_DIRS
from utils.reporting import report_validation

OPERATION = "Transit Validator"
TRANSIT_DIR = TRANSIT_DIRS["processed"]
REQUIRED_COLUMNS = (
    "Scheduled Date",
    "Scheduled Time",
    "Longitude",
    "Latitude",
)


def parse_args(args=None):
    parser = academic_year_parser("Validate processed Transit data for an academic year (Sep-Apr).")
    return parser.parse_args(args)


def validate_transit_data(year, transit_dir=TRANSIT_DIR):
    transit_dir = Path(transit_dir)
    if not transit_dir.is_dir():
        return [f"Required Transit directory does not exist: {transit_dir}"]
    return check_monthly_csv_files(
        transit_dir, academic_year_months(year), transit_filename, REQUIRED_COLUMNS
    )


def main(args=None):
    year = parse_args(args).year
    return report_validation(OPERATION, academic_year_label(year), validate_transit_data(year))


if __name__ == "__main__":
    raise SystemExit(main())
