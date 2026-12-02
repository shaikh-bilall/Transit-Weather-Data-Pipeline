#!/usr/bin/env python3
"""Validate an academic year's processed pass-up files."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import academic_year_parser
from utils.csv_checks import check_monthly_csv_files
from utils.filenames import passup_neighborhood_filename
from utils.months import academic_year_label, academic_year_months
from utils.paths import PASSUP_DIRS
from utils.reporting import report_validation

OPERATION = "Pass-up Validator"
PASSUP_DIR = PASSUP_DIRS["processed"]
REQUIRED_COLUMNS = (
    "Pass-Up ID",
    "Date",
    "Time",
    "Route Number",
    "Route Destination",
    "Longitude",
    "Latitude",
    "Neighborhood Name",
)


def parse_args(args=None):
    parser = academic_year_parser("Validate processed Pass-up data for an academic year (Sep-Apr).")
    return parser.parse_args(args)


def validate_passup_data(year, passup_dir=PASSUP_DIR):
    passup_dir = Path(passup_dir)
    if not passup_dir.is_dir():
        return [f"Required Pass-up directory does not exist: {passup_dir}"]
    return check_monthly_csv_files(
        passup_dir, academic_year_months(year), passup_neighborhood_filename, REQUIRED_COLUMNS
    )


def main(args=None):
    year = parse_args(args).year
    return report_validation(OPERATION, academic_year_label(year), validate_passup_data(year))


if __name__ == "__main__":
    raise SystemExit(main())
