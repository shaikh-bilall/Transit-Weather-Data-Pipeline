#!/usr/bin/env python3
"""Download and clean Transit data for an academic year."""

import argparse
import subprocess
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = PIPELINE_DIR.parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
MONTHLY_DOWNLOADER = PACKAGE_DIR / "downloader" / "monthly-transit-download.py"
TRANSIT_CLEANER = PACKAGE_DIR / "cleaner" / "transit-cleaner.py"


def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Download and clean Transit data for an academic year (Sep-Apr)."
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
    """Run one downloader or cleaner and return its exit code."""
    command = [sys.executable, str(script), *arguments]
    print(f"  {label}")
    result = subprocess.run(command, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        print(f"  Failed: {label} (exit code {result.returncode})")
    return result.returncode


def main(args=None):
    """Run the monthly downloader and cleaner for an academic year."""
    config = parse_args(args)
    months = get_academic_year_months(config.year)
    failures = []

    print(f"Transit pipeline: academic year {config.year}-{config.year + 1}")
    for year, month in months:
        print(f"\n{year}-{month:02d}")
        download_status = run_script(
            MONTHLY_DOWNLOADER,
            ["--year", str(year), "--month", str(month)],
            "Downloading monthly source data",
        )
        clean_status = run_script(
            TRANSIT_CLEANER,
            [
                "--input-filename",
                f"on_time_performance_{year}_{month:02d}.csv",
            ],
            "Cleaning monthly source data",
        )
        if download_status != 0:
            failures.append(f"{year}-{month:02d} download")
        if clean_status != 0:
            failures.append(f"{year}-{month:02d} clean")

    if failures:
        print(f"\nTransit pipeline failed for {len(failures)} step(s):")
        for failure in failures:
            print(f"  {failure}")
        return 1

    print(f"\nTransit pipeline completed all {len(months)} months.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())