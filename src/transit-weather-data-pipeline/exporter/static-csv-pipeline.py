#!/usr/bin/env python3
"""Download static CSV datasets and match transit stops to neighborhoods."""

import subprocess
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = PIPELINE_DIR.parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
NEIGHBORHOOD_DOWNLOADER = PACKAGE_DIR / "downloader" / "neighborhood-download.py"
STATIC_DATA_DOWNLOADER = PACKAGE_DIR / "downloader" / "download-static-data.py"
STOPS_DOWNLOADER = PACKAGE_DIR / "downloader" / "stops-download.py"
ROUTES_DOWNLOADER = PACKAGE_DIR / "downloader" / "route-download.py"
ROUTE_CLEANER = PACKAGE_DIR / "cleaner" / "route-cleaner.py"
STOP_NEIGHBORHOOD_MERGER = PACKAGE_DIR / "cleaner" / "stop-neighborhood-merger.py"
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    NEIGHBORHOOD_DIRS,
    NEIGHBORHOOD_FILENAME,
    ROUTES_DIRS,
    STOPS_DIRS,
    require_file,
    report_failure,
    report_success,
)

NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
STOPS_CSV = STOPS_DIRS["staging"] / "Stops.csv"
STAGING_ROUTES_CSV = ROUTES_DIRS["staging"] / "Routes.csv"
ROUTES_CSV = ROUTES_DIRS["processed"] / "Routes.csv"
MERGED_STOPS_CSV = STOPS_DIRS["processed"] / "Stops-With-Neighborhoods.csv"


def run_script(script, arguments, label):
    """Run one downloader or merger and return its exit code."""
    command = [sys.executable, str(script), *arguments]
    try:
        result = subprocess.run(command, cwd=PROJECT_ROOT)
    except OSError:
        return 1
    return result.returncode


def main():
    """Download the static datasets and create the stop-neighborhood lookup."""
    failures = []

    static_data_label = "Static data download"
    if run_script(STATIC_DATA_DOWNLOADER, [], static_data_label) != 0:
        failures.append(static_data_label)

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

    routes_label = "Routes download"
    has_routes = run_script(ROUTES_DOWNLOADER, [], routes_label) == 0
    if not has_routes:
        failures.append(routes_label)
    elif not require_file(STAGING_ROUTES_CSV, "Routes downloader output"):
        failures.append("Routes dataset missing")
    else:
        cleaner_label = "Routes clean"
        if run_script(ROUTE_CLEANER, [], cleaner_label) != 0:
            failures.append(cleaner_label)
        elif not require_file(ROUTES_CSV, "Routes cleaner output"):
            failures.append("Routes dataset missing")

    if has_neighborhoods and has_stops:
        merge_label = "Stop-neighborhood merge"
        if run_script(STOP_NEIGHBORHOOD_MERGER, [], merge_label) != 0:
            failures.append(merge_label)
        elif not require_file(MERGED_STOPS_CSV, "Stop-neighborhood merger output"):
            failures.append(f"{merge_label} output missing")

    if failures:
        report_failure(
            "Static CSV Pipeline",
            f"{len(failures)} step(s) failed: {'; '.join(failures)}.",
        )
        return 1

    report_success(
        "Static CSV Pipeline",
        "static datasets were processed successfully.",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())