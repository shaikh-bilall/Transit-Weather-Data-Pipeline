#!/usr/bin/env python3
"""Download and clean an academic year's monthly transit on-time performance data.

Every month is downloaded at the same time; cleaning then runs one month at a time.
"""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import transit_filename, transit_source_stem
from utils.files import file_step
from utils.months import academic_year_months, month_label
from utils.paths import TRANSIT_DIRS
from utils.reporting import exit_code, report_outcome
from utils.scripts import (
    first_failure,
    month_arguments,
    run_script,
    run_scripts_concurrently,
    step_failure,
)

OPERATION = "Transit Pipeline"
MONTHLY_DOWNLOADER = WORKERS_DIR / "downloader" / "monthly-transit-download.py"
TRANSIT_CLEANER = WORKERS_DIR / "cleaner" / "transit-cleaner.py"
STAGING_DIR = TRANSIT_DIRS["staging"]
PROCESSED_DIR = TRANSIT_DIRS["processed"]


def parse_args(args=None):
    parser = academic_year_parser("Download and clean Transit data for an academic year (Sep-Apr).")
    return parser.parse_args(args)


def download_months(months):
    """Download every month at the same time; return {(year, month): download failure or None}."""
    reasons = run_scripts_concurrently(
        (MONTHLY_DOWNLOADER, month_arguments(year, month)) for year, month in months
    )
    return {period: step_failure("download", reason) for period, reason in zip(months, reasons)}


def month_failure(year, month, download_failure):
    source_filename = f"{transit_source_stem(year, month)}.csv"
    return first_failure([
        lambda: download_failure,
        lambda: file_step("download", STAGING_DIR / source_filename),
        lambda: step_failure("clean", run_script(TRANSIT_CLEANER, ["--input-filename", source_filename])),
        lambda: file_step("clean", PROCESSED_DIR / transit_filename(year, month)),
    ])


def main(args=None):
    months = academic_year_months(parse_args(args).year)
    download_failures = download_months(months)
    return exit_code([
        report_outcome(
            OPERATION, month_label(year, month), month_failure(year, month, download_failures[(year, month)])
        )
        for year, month in months
    ])


if __name__ == "__main__":
    raise SystemExit(main())
