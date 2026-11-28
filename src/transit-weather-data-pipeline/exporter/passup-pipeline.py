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
NEIGHBORHOOD_DOWNLOADER = PACKAGE_DIR / "downloader" / "neighborhood-download.py"
CLEANER = PACKAGE_DIR / "cleaner" / "passup-cleaner.py"
NEIGHBORHOOD_MERGER = PACKAGE_DIR / "cleaner" / "passup-neighborhood-merger.py"
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    MONTH_ABBR,
    NEIGHBORHOOD_DIRS,
    NEIGHBORHOOD_FILENAME,
    PASSUP_DIRS,
    require_file,
)  # noqa: E402

RAW_DIR = PASSUP_DIRS["raw"]
STAGING_DIR = PASSUP_DIRS["staging"]
PROCESSED_DIR = PASSUP_DIRS["processed"]
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["raw"] / NEIGHBORHOOD_FILENAME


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


def find_source_file(directory):
    """Return a pass-up source file after checking its input directory."""
    directory = Path(directory)
    if not directory.is_dir():
        print(f"  Failed: pass-up source directory not found: {directory}")
        return None

    matches = sorted(
        path for path in directory.glob("Transit_Pass-ups_*.csv") if path.is_file()
    )
    if not matches:
        print(f"  Failed: no pass-up source file found in {directory}")
        return None
    return matches[-1]


def main(args=None):
    """Run one download and monthly pass-up processing for September-April."""
    config = parse_args(args)
    year = config.year
    months = get_academic_year_months(year)
    failures = []

    print(f"Pass-up pipeline: academic year {year}-{year + 1}")
    neighborhood_label = "Neighborhood download"
    has_neighborhoods = (
        run_script(NEIGHBORHOOD_DOWNLOADER, [], neighborhood_label) == 0
    )
    if not has_neighborhoods:
        failures.append(neighborhood_label)
    else:
        has_neighborhoods = require_file(
            NEIGHBORHOODS_CSV, "Neighborhood downloader output"
        )
        if not has_neighborhoods:
            failures.append("Neighborhood dataset missing")

    download_label = f"Pass-up download ({year})"
    source_available = False
    if run_script(DOWNLOADER, ["--year", str(year)], download_label) != 0:
        failures.append(download_label)
    else:
        input_path = find_source_file(RAW_DIR)
        if input_path is None:
            failures.append("Pass-up download output missing")
        else:
            source_available = require_file(input_path, "Pass-up downloader output")
            if not source_available:
                failures.append("Pass-up download output missing")

    if source_available:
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
                continue

            input_filename = f"PassUp-{abbreviation}-{month_year}.csv"
            staged_path = STAGING_DIR / input_filename
            if not require_file(staged_path, "Pass-up cleaner output"):
                failures.append(f"{label} output missing")
                continue

            if not has_neighborhoods:
                continue

            label = f"Pass-up neighborhood merge ({abbreviation}-{month_year})"
            if (
                run_script(
                    NEIGHBORHOOD_MERGER,
                    ["--input-filename", input_filename],
                    label,
                )
                != 0
            ):
                failures.append(label)
                continue

            output_path = PROCESSED_DIR / f"{staged_path.stem}-by-Neighborhood.csv"
            if not require_file(output_path, "Pass-up neighborhood merger output"):
                failures.append(f"{label} output missing")

    if failures:
        print(f"\nPass-up pipeline failed for {len(failures)} step(s):")
        for failure in failures:
            print(f"  {failure}")
        return 1

    print(f"\nPass-up pipeline completed all {len(months)} months.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())