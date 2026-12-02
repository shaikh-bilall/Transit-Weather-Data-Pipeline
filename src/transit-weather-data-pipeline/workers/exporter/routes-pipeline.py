#!/usr/bin/env python3
"""Download and clean an academic year's GTFS routes and their destinations."""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import routes_filename
from utils.files import file_step
from utils.months import academic_year_label
from utils.paths import ROUTES_DIRS
from utils.reporting import exit_code, report_outcome
from utils.scripts import first_failure, run_script, step_failure, year_arguments

OPERATION = "Routes Pipeline"
ROUTES_DOWNLOADER = WORKERS_DIR / "downloader" / "route-download.py"
ROUTE_CLEANER = WORKERS_DIR / "cleaner" / "route-cleaner.py"


def parse_args(args=None):
    parser = academic_year_parser(
        "Download and process the GTFS routes of an academic year (Sep-Apr)."
    )
    return parser.parse_args(args)


def year_failure(year):
    arguments = year_arguments(year)
    routes_csv = ROUTES_DIRS["processed"] / routes_filename(year)
    return first_failure([
        lambda: step_failure("download", run_script(ROUTES_DOWNLOADER, arguments)),
        lambda: step_failure("clean", run_script(ROUTE_CLEANER, arguments)),
        lambda: file_step("clean", routes_csv),
    ])


def main(args=None):
    year = parse_args(args).year
    return exit_code([report_outcome(OPERATION, academic_year_label(year), year_failure(year))])


if __name__ == "__main__":
    raise SystemExit(main())
