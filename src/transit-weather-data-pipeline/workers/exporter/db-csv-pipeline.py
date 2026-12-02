#!/usr/bin/env python3
"""Write the data/db/ table CSVs for an academic year.

Runs after the other exporters, from their data/processed/ outputs. Tables are
written parents first, since each writer drops rows that reference nothing:
the static tables, then each month's TimeAndWeather and Performance, then each
month's PassUp once its route labels are resolved. A month is reported once its
PassUp is written, covering all three of its tables.
"""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import passup_resolved_filename
from utils.files import file_step
from utils.months import academic_year_months, month_label
from utils.paths import PASSUP_DIRS
from utils.reporting import exit_code, report_outcome
from utils.scripts import first_failure, month_arguments, run_script, step_failure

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


def write_static_tables():
    return report_outcome(
        OPERATION, "Static tables", step_failure("write", run_script(STATIC_WRITER, []))
    )


def write_weather_and_performance(months):
    """Return {(year, month): the first failed write, or None}."""
    failures = {}
    for year, month in months:
        arguments = month_arguments(year, month)
        weather = step_failure("TimeAndWeather write", run_script(WEATHER_WRITER, arguments))
        performance = step_failure("Performance write", run_script(TRANSIT_WRITER, arguments))
        failures[(year, month)] = weather or performance
    return failures


def passup_failure(year, month):
    arguments = month_arguments(year, month)
    return first_failure([
        lambda: step_failure("route resolution", run_script(ROUTE_NORMALIZER, arguments)),
        lambda: file_step("route resolution", PASSUP_DIRS["processed"] / passup_resolved_filename(year, month)),
        lambda: step_failure("PassUp write", run_script(PASSUP_WRITER, arguments)),
    ])


def write_passups(months, earlier_failures):
    """Write each month's PassUp and report the month; return whether each passed."""
    passed = []
    for year, month in months:
        failure = passup_failure(year, month)
        passed.append(report_outcome(OPERATION, month_label(year, month), earlier_failures[(year, month)] or failure))
    return passed


def main(args=None):
    months = academic_year_months(parse_args(args).year)
    static_written = write_static_tables()
    earlier_failures = write_weather_and_performance(months)
    return exit_code([static_written, *write_passups(months, earlier_failures)])


if __name__ == "__main__":
    raise SystemExit(main())
