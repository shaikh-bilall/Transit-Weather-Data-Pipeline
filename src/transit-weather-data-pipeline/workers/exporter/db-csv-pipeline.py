#!/usr/bin/env python3
"""Write the data/db/ table CSVs for an academic year.

Runs after the other exporters, from their data/processed/ outputs. Tables are
written parents first, since each writer drops rows that reference nothing:
the static tables, then each month's TimeAndWeather and Performance, then each
month's PassUp once its route labels are resolved.
"""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import passup_resolved_filename
from utils.files import missing_file_error, require_file
from utils.months import academic_year_months
from utils.paths import PASSUP_DIRS
from utils.reporting import report_steps
from utils.scripts import month_arguments, run_script

OPERATION = "Database CSV Pipeline"
WRITER_DIR = WORKERS_DIR / "writer"
STATIC_WRITER = WRITER_DIR / "db-static-writer.py"
WEATHER_WRITER = WRITER_DIR / "db-weather-writer.py"
TRANSIT_WRITER = WRITER_DIR / "db-transit-writer.py"
PASSUP_WRITER = WRITER_DIR / "db-passup-writer.py"
ROUTE_NORMALIZER = WORKERS_DIR / "merger" / "passup-route-normalizer.py"


def parse_args(args=None):
    parser = academic_year_parser("Write the data/db/ table CSVs for an academic year (Sep-Apr).")
    return parser.parse_args(args)


def write_static_tables(failures):
    if run_script(STATIC_WRITER, []) != 0:
        failures.append("Database static tables")


def write_weather_and_performance(months, failures):
    for year, month in months:
        period = f"{year}-{month:02d}"
        if run_script(WEATHER_WRITER, month_arguments(year, month)) != 0:
            failures.append(f"TimeAndWeather {period}")
        if run_script(TRANSIT_WRITER, month_arguments(year, month)) != 0:
            failures.append(f"Performance {period}")


def write_passups(months, failures):
    for year, month in months:
        period = f"{year}-{month:02d}"
        if run_script(ROUTE_NORMALIZER, month_arguments(year, month)) != 0:
            failures.append(f"Pass-up route resolution {period}")
            continue
        resolved = PASSUP_DIRS["processed"] / passup_resolved_filename(year, month)
        if not require_file(resolved):
            failures.append(missing_file_error(resolved))
            continue
        if run_script(PASSUP_WRITER, month_arguments(year, month)) != 0:
            failures.append(f"PassUp {period}")


def main(args=None):
    year = parse_args(args).year
    months = academic_year_months(year)
    failures = []
    write_static_tables(failures)
    write_weather_and_performance(months, failures)
    write_passups(months, failures)
    return report_steps(
        OPERATION, failures, f"academic year {year}-{year + 1} was written to data/db/ successfully."
    )


if __name__ == "__main__":
    raise SystemExit(main())
