#!/usr/bin/env python3
"""Download and clean an academic year's monthly transit on-time performance data."""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import transit_filename, transit_source_stem
from utils.files import missing_file_error, require_file
from utils.months import academic_year_months
from utils.paths import TRANSIT_DIRS
from utils.reporting import report_steps
from utils.scripts import month_arguments, run_script

OPERATION = "Transit Pipeline"
MONTHLY_DOWNLOADER = WORKERS_DIR / "downloader" / "monthly-transit-download.py"
TRANSIT_CLEANER = WORKERS_DIR / "cleaner" / "transit-cleaner.py"
STAGING_DIR = TRANSIT_DIRS["staging"]
PROCESSED_DIR = TRANSIT_DIRS["processed"]


def parse_args(args=None):
    parser = academic_year_parser("Download and clean Transit data for an academic year (Sep-Apr).")
    return parser.parse_args(args)


def month_failure(year, month):
    """Download and clean one month; return the step that failed, or None."""
    if run_script(MONTHLY_DOWNLOADER, month_arguments(year, month)) != 0:
        return f"{year}-{month:02d} download"
    source_filename = f"{transit_source_stem(year, month)}.csv"
    source_path = STAGING_DIR / source_filename
    if not require_file(source_path):
        return missing_file_error(source_path)
    if run_script(TRANSIT_CLEANER, ["--input-filename", source_filename]) != 0:
        return f"{year}-{month:02d} clean"
    output_path = PROCESSED_DIR / transit_filename(year, month)
    if not require_file(output_path):
        return missing_file_error(output_path)
    return None


def main(args=None):
    academic_year = parse_args(args).year
    failures = [
        failure
        for year, month in academic_year_months(academic_year)
        if (failure := month_failure(year, month)) is not None
    ]
    return report_steps(
        OPERATION,
        failures,
        f"academic year {academic_year}-{academic_year + 1} was processed successfully.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
