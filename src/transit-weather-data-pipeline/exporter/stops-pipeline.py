#!/usr/bin/env python3
"""Download, clean and merge an academic year's GTFS stops.

1. stops-download.py downloads the year's GTFS archives (data/raw/gtfs/);
2. stops-cleaner.py unions their stops (data/staging/stops/Stops-<Year>.csv);
3. stop-neighborhood-merger.py matches them to neighborhoods
   (data/processed/stops/Stops-With-Neighborhoods-<Year>.csv).

Runs after the static exporter, which downloads the neighborhoods.
"""

import argparse
import subprocess
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = PIPELINE_DIR.parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
STOPS_DOWNLOADER = PACKAGE_DIR / "downloader" / "stops-download.py"
STOPS_CLEANER = PACKAGE_DIR / "cleaner" / "stops-cleaner.py"
STOP_NEIGHBORHOOD_MERGER = PACKAGE_DIR / "merger" / "stop-neighborhood-merger.py"
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    NEIGHBORHOOD_DIRS,
    NEIGHBORHOOD_FILENAME,
    STOPS_DIRS,
    merged_stops_filename,
    missing_file_error,
    report_failure,
    report_success,
    require_file,
    stops_filename,
)

NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME


def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Download and process the GTFS stops of an academic year (Sep-Apr)."
    )
    parser.add_argument(
        "year",
        type=int,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def run_script(script, arguments, label):
    """Run one downloader, cleaner or merger and return its exit code."""
    command = [sys.executable, str(script), *arguments]
    try:
        result = subprocess.run(command, cwd=PROJECT_ROOT)
    except OSError:
        return 1
    return result.returncode


def main(args=None):
    """Download, clean, then match the year's stops to neighborhoods."""
    config = parse_args(args)
    year = config.year
    year_arguments = ["--year", str(year)]
    failures = []

    stops_csv = STOPS_DIRS["staging"] / stops_filename(year)
    merged_csv = STOPS_DIRS["processed"] / merged_stops_filename(year)

    download_label = f"Stops download ({year})"
    clean_label = f"Stops clean ({year})"
    merge_label = f"Stop-neighborhood merge ({year})"
    if run_script(STOPS_DOWNLOADER, year_arguments, download_label) != 0:
        failures.append(download_label)
    elif run_script(STOPS_CLEANER, year_arguments, clean_label) != 0:
        failures.append(clean_label)
    elif not require_file(stops_csv, "Stops cleaner output"):
        failures.append(missing_file_error(stops_csv))
    elif not require_file(NEIGHBORHOODS_CSV, "Neighborhood downloader output"):
        failures.append(missing_file_error(NEIGHBORHOODS_CSV))
    elif run_script(STOP_NEIGHBORHOOD_MERGER, year_arguments, merge_label) != 0:
        failures.append(merge_label)
    elif not require_file(merged_csv, "Stop-neighborhood merger output"):
        failures.append(missing_file_error(merged_csv))

    if failures:
        report_failure(
            "Stops Pipeline",
            f"{len(failures)} step(s) failed: {'; '.join(failures)}.",
        )
        return 1

    report_success(
        "Stops Pipeline",
        f"academic year {year}-{year + 1} was processed successfully.",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
