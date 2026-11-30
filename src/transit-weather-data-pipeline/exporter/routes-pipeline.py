#!/usr/bin/env python3
"""Download and clean an academic year's GTFS routes.

1. route-download.py downloads the year's GTFS archives (data/raw/gtfs/);
2. route-cleaner.py unions their route/destination pairs
   (data/processed/routes/Routes-<Year>.csv).
"""

import argparse
import subprocess
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = PIPELINE_DIR.parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
ROUTES_DOWNLOADER = PACKAGE_DIR / "downloader" / "route-download.py"
ROUTE_CLEANER = PACKAGE_DIR / "cleaner" / "route-cleaner.py"
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    ROUTES_DIRS,
    missing_file_error,
    report_failure,
    report_success,
    require_file,
    routes_filename,
)


def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Download and process the GTFS routes of an academic year (Sep-Apr)."
    )
    parser.add_argument(
        "year",
        type=int,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def run_script(script, arguments, label):
    """Run one downloader or cleaner and return its exit code."""
    command = [sys.executable, str(script), *arguments]
    try:
        result = subprocess.run(command, cwd=PROJECT_ROOT)
    except OSError:
        return 1
    return result.returncode


def main(args=None):
    """Download, then clean, the year's routes."""
    config = parse_args(args)
    year = config.year
    year_arguments = ["--year", str(year)]
    failures = []

    routes_csv = ROUTES_DIRS["processed"] / routes_filename(year)

    download_label = f"Routes download ({year})"
    clean_label = f"Routes clean ({year})"
    if run_script(ROUTES_DOWNLOADER, year_arguments, download_label) != 0:
        failures.append(download_label)
    elif run_script(ROUTE_CLEANER, year_arguments, clean_label) != 0:
        failures.append(clean_label)
    elif not require_file(routes_csv, "Routes cleaner output"):
        failures.append(missing_file_error(routes_csv))

    if failures:
        report_failure(
            "Routes Pipeline",
            f"{len(failures)} step(s) failed: {'; '.join(failures)}.",
        )
        return 1

    report_success(
        "Routes Pipeline",
        f"academic year {year}-{year + 1} was processed successfully.",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
