#!/usr/bin/env python3
"""Download, clean, and merge pass-up data for an academic year."""

import argparse
import subprocess
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = PIPELINE_DIR.parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
DOWNLOADER = PACKAGE_DIR / "downloader" / "passup-download.py"
CLEANER = PACKAGE_DIR / "cleaner" / "passup-cleaner.py"
NEIGHBORHOOD_MERGER = PACKAGE_DIR / "cleaner" / "passup-neighborhood-merger.py"
sys.path.insert(0, str(PACKAGE_DIR))

from utils import MONTH_ABBR  # noqa: E402


def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Download and process pass-up data for an academic year (Sep-Apr)."
    )
    parser.add_argument(
        "year",
        type=int,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def get_academic_year_months(year):
    """Return (year, month) pairs from September through the following April."""
    return [(year, month) for month in range(9, 13)] + [
        (year + 1, month) for month in range(1, 5)
    ]


def run_script(script, arguments, label):
    """Run one downloader, cleaner, or merger and return its exit code."""
    command = [sys.executable, str(script), *arguments]
    print(f"  {label}")
    try:
        result = subprocess.run(command, cwd=PROJECT_ROOT)
    except OSError as error:
        print(f"  Failed: {label} ({error})")
        return 1
    if result.returncode != 0:
        print(f"  Failed: {label} (exit code {result.returncode})")
    return result.returncode


def main(args=None):
    """Run one download and monthly pass-up processing for September-April."""
    config = parse_args(args)
    year = config.year
    months = get_academic_year_months(year)
    failures = []

    print(f"Pass-up pipeline: academic year {year}-{year + 1}")
    download_label = f"Pass-up download ({year})"
    if run_script(DOWNLOADER, ["--year", str(year)], download_label) != 0:
        failures.append(download_label)

    for month_year, month in months:
        abbreviation = MONTH_ABBR[month]
        label = f"Pass-up clean ({abbreviation}-{month_year})"
        if (
            run_script(
                CLEANER,
                ["--year", str(month_year), "--month", str(month)],
                label,
            )
            != 0
        ):
            failures.append(label)

        label = f"Pass-up neighborhood merge ({abbreviation}-{month_year})"
        if (
            run_script(
                NEIGHBORHOOD_MERGER,
                ["--input-filename", f"PassUp-{abbreviation}-{month_year}.csv"],
                label,
            )
            != 0
        ):
            failures.append(label)

    if failures:
        print(f"\nPass-up pipeline failed for {len(failures)} step(s):")
        for failure in failures:
            print(f"  {failure}")
        return 1

    print(f"\nPass-up pipeline completed all {len(months)} months.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())