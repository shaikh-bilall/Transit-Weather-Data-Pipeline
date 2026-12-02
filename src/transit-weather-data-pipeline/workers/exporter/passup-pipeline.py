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
from utils.files import file_step, matching_files
from utils.months import academic_year_months, month_label
from utils.paths import NEIGHBORHOOD_DIRS, PASSUP_DIRS
from utils.reporting import exit_code, report_outcome
from utils.scripts import first_failure, month_arguments, run_script, step_failure, year_arguments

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


def neighborhoods_failure():
    return first_failure([
        lambda: step_failure("neighborhood download", run_script(NEIGHBORHOOD_DOWNLOADER, [])),
        lambda: file_step("neighborhood download", NEIGHBORHOODS_CSV),
    ])


def passups_failure(year):
    def source_failure():
        source = find_source_file(RAW_DIR)
        if source is None:
            return f"download: no pass-up snapshot matching {PASSUP_SNAPSHOT_GLOB} in {RAW_DIR}"
        return file_step("download", source)

    return first_failure([
        lambda: step_failure("download", run_script(DOWNLOADER, year_arguments(year))),
        source_failure,
    ])


def month_failure(year, month, download_failure, neighborhood_failure):
    filename = passup_filename(year, month)
    return first_failure([
        lambda: download_failure,
        lambda: step_failure("clean", run_script(CLEANER, month_arguments(year, month))),
        lambda: file_step("clean", STAGING_DIR / filename),
        lambda: neighborhood_failure,
        lambda: step_failure("neighborhood merge", run_script(NEIGHBORHOOD_MERGER, ["--input-filename", filename])),
        lambda: file_step("neighborhood merge", PROCESSED_DIR / passup_neighborhood_filename(year, month)),
    ])


def main(args=None):
    year = parse_args(args).year
    neighborhood_failure = neighborhoods_failure()
    download_failure = passups_failure(year)
    return exit_code([
        report_outcome(
            OPERATION,
            month_label(month_year, month),
            month_failure(month_year, month, download_failure, neighborhood_failure),
        )
        for month_year, month in academic_year_months(year)
    ])


if __name__ == "__main__":
    raise SystemExit(main())
