#!/usr/bin/env python3
"""Download static CSV datasets and match transit stops to neighborhoods."""

import subprocess
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = PIPELINE_DIR.parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
NEIGHBORHOOD_DOWNLOADER = PACKAGE_DIR / "downloader" / "neighborhood-download.py"
STOPS_DOWNLOADER = PACKAGE_DIR / "downloader" / "stops-download.py"
STOP_NEIGHBORHOOD_MERGER = PACKAGE_DIR / "cleaner" / "stop-neighborhood-merger.py"
sys.path.insert(0, str(PACKAGE_DIR))

from utils import NEIGHBORHOOD_DIRS, NEIGHBORHOOD_FILENAME, STOPS_DIRS, require_file

NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
STOPS_CSV = STOPS_DIRS["processed"] / "Stops.csv"
MERGED_STOPS_CSV = STOPS_DIRS["processed"] / "Stops-With-Neighborhoods.csv"


def run_script(script, arguments, label):
    """Run one downloader or merger and return its exit code."""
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


def main():
    """Download the static datasets and create the stop-neighborhood lookup."""
    failures = []
    print("Static CSV pipeline")

    neighborhood_label = "Neighborhood download"
    has_neighborhoods = run_script(
        NEIGHBORHOOD_DOWNLOADER, [], neighborhood_label
    ) == 0
    if not has_neighborhoods:
        failures.append(neighborhood_label)
    elif not require_file(NEIGHBORHOODS_CSV, "Neighborhood downloader output"):
        failures.append("Neighborhood dataset missing")
        has_neighborhoods = False

    stops_label = "Stops download"
    has_stops = run_script(STOPS_DOWNLOADER, [], stops_label) == 0
    if not has_stops:
        failures.append(stops_label)
    elif not require_file(STOPS_CSV, "Stops downloader output"):
        failures.append("Stops dataset missing")
        has_stops = False

    if has_neighborhoods and has_stops:
        merge_label = "Stop-neighborhood merge"
        if run_script(STOP_NEIGHBORHOOD_MERGER, [], merge_label) != 0:
            failures.append(merge_label)
        elif not require_file(MERGED_STOPS_CSV, "Stop-neighborhood merger output"):
            failures.append(f"{merge_label} output missing")

    if failures:
        print(f"\nStatic CSV pipeline failed for {len(failures)} step(s):")
        for failure in failures:
            print(f"  {failure}")
        return 1

    print("\nStatic CSV pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())