#!/usr/bin/env python3
"""Write the data/db/ table CSVs for an academic year.

Runs after the static, transit, weather and pass-up exporters, from their
data/processed/ outputs:

1. Neighborhood.csv, BusStop.csv and BusRoute.csv (static and per-year GTFS);
2. each month's TimeAndWeather and Performance shards, extending StoppedAt.csv;
3. each month's pass-up route resolution, then its PassUp shard.
"""

import argparse
import subprocess
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = PIPELINE_DIR.parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
MERGER_DIR = PACKAGE_DIR / "merger"
WRITER_DIR = PACKAGE_DIR / "writer"
STATIC_WRITER = WRITER_DIR / "db-static-writer.py"
WEATHER_WRITER = WRITER_DIR / "db-weather-writer.py"
TRANSIT_WRITER = WRITER_DIR / "db-transit-writer.py"
ROUTE_NORMALIZER = MERGER_DIR / "passup-route-normalizer.py"
PASSUP_WRITER = WRITER_DIR / "db-passup-writer.py"
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    MONTH_ABBR,
    PASSUP_DIRS,
    missing_file_error,
    report_failure,
    report_success,
    require_file,
)

def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Write the data/db/ table CSVs for an academic year (Sep-Apr)."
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
    """Run one writer or normalizer and return its exit code."""
    command = [sys.executable, str(script), *arguments]
    try:
        result = subprocess.run(command, cwd=PROJECT_ROOT)
    except OSError:
        return 1
    return result.returncode


def month_arguments(year, month):
    return ["--year", str(year), "--month", str(month)]


def main(args=None):
    """Write the static tables, then each month's shards, for one academic year."""
    config = parse_args(args)
    year = config.year
    months = get_academic_year_months(year)
    failures = []

    if run_script(STATIC_WRITER, [], "Database static tables") != 0:
        failures.append("Database static tables")

    for month_year, month in months:
        period = f"{month_year}-{month:02d}"
        if run_script(WEATHER_WRITER, month_arguments(month_year, month), "Weather") != 0:
            failures.append(f"TimeAndWeather {period}")
        if run_script(TRANSIT_WRITER, month_arguments(month_year, month), "Transit") != 0:
            failures.append(f"Performance {period}")

    # Route resolution matches against the year's processed routes (BusRoute).
    for month_year, month in months:
        period = f"{month_year}-{month:02d}"
        if run_script(
            ROUTE_NORMALIZER, month_arguments(month_year, month), "Route resolution"
        ) != 0:
            failures.append(f"Pass-up route resolution {period}")
            continue
        resolved = (
            PASSUP_DIRS["processed"]
            / f"PassUp-{MONTH_ABBR[month]}-{month_year}-Route-Resolved.csv"
        )
        if not require_file(resolved, "Pass-up route normalizer output"):
            failures.append(missing_file_error(resolved))
            continue
        if run_script(PASSUP_WRITER, month_arguments(month_year, month), "PassUp") != 0:
            failures.append(f"PassUp {period}")

    if failures:
        report_failure(
            "Database CSV Pipeline",
            f"{len(failures)} step(s) failed: {'; '.join(failures)}.",
        )
        return 1

    report_success(
        "Database CSV Pipeline",
        f"academic year {year}-{year + 1} was written to data/db/ successfully.",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
