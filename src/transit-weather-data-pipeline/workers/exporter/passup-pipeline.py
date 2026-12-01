#!/usr/bin/env python3
"""Download, clean and match an academic year's pass-ups to neighborhoods.

The pass-up source is one all-time snapshot, downloaded once and split into months.
"""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import (
    NEIGHBORHOOD_FILENAME,
    PASSUP_SNAPSHOT_GLOB,
    passup_filename,
    passup_neighborhood_filename,
)
from utils.files import matching_files, missing_file_error, require_file
from utils.months import MONTH_ABBR, academic_year_months
from utils.paths import NEIGHBORHOOD_DIRS, PASSUP_DIRS
from utils.reporting import report_steps
from utils.scripts import month_arguments, run_script, year_arguments

OPERATION = "Pass-up Pipeline"
DOWNLOADER = WORKERS_DIR / "downloader" / "passup-download.py"
NEIGHBORHOOD_DOWNLOADER = WORKERS_DIR / "downloader" / "neighborhood-download.py"
CLEANER = WORKERS_DIR / "cleaner" / "passup-cleaner.py"
NEIGHBORHOOD_MERGER = WORKERS_DIR / "merger" / "passup-neighborhood-merger.py"

RAW_DIR = PASSUP_DIRS["raw"]
STAGING_DIR = PASSUP_DIRS["staging"]
PROCESSED_DIR = PASSUP_DIRS["processed"]
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME


def parse_args(args=None):
    parser = academic_year_parser("Download and process pass-up data for an academic year (Sep-Apr).")
    return parser.parse_args(args)


def find_source_file(directory):
    matches = matching_files(directory, PASSUP_SNAPSHOT_GLOB)
    return matches[-1] if matches else None


def download_neighborhoods(failures):
    if run_script(NEIGHBORHOOD_DOWNLOADER, []) != 0:
        failures.append("Neighborhood download")
        return False
    if not require_file(NEIGHBORHOODS_CSV):
        failures.append(missing_file_error(NEIGHBORHOODS_CSV))
        return False
    return True


def download_passups(year, failures):
    label = f"Pass-up download ({year})"
    if run_script(DOWNLOADER, year_arguments(year)) != 0:
        failures.append(label)
        return False
    source = find_source_file(RAW_DIR)
    if source is None:
        failures.append("Pass-up download output missing")
        return False
    if not require_file(source):
        failures.append(missing_file_error(source))
        return False
    return True


def clean_month(year, month, failures):
    period = f"{MONTH_ABBR[month]}-{year}"
    if run_script(CLEANER, month_arguments(year, month)) != 0:
        failures.append(f"Pass-up clean ({period})")
        return False
    staged_path = STAGING_DIR / passup_filename(year, month)
    if not require_file(staged_path):
        failures.append(missing_file_error(staged_path))
        return False
    return True


def merge_month(year, month, failures):
    label = f"Pass-up neighborhood merge ({MONTH_ABBR[month]}-{year})"
    if run_script(NEIGHBORHOOD_MERGER, ["--input-filename", passup_filename(year, month)]) != 0:
        failures.append(label)
        return
    output_path = PROCESSED_DIR / passup_neighborhood_filename(year, month)
    if not require_file(output_path):
        failures.append(missing_file_error(output_path))


def main(args=None):
    year = parse_args(args).year
    failures = []
    has_neighborhoods = download_neighborhoods(failures)
    if download_passups(year, failures):
        for month_year, month in academic_year_months(year):
            if clean_month(month_year, month, failures) and has_neighborhoods:
                merge_month(month_year, month, failures)
    return report_steps(
        OPERATION, failures, f"academic year {year}-{year + 1} was processed successfully."
    )


if __name__ == "__main__":
    raise SystemExit(main())
