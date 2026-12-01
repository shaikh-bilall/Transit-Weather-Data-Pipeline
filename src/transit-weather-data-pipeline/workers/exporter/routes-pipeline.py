#!/usr/bin/env python3
"""Download and clean an academic year's GTFS routes and their destinations."""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import routes_filename
from utils.files import missing_file_error, require_file
from utils.paths import ROUTES_DIRS
from utils.reporting import report_steps
from utils.scripts import run_script, year_arguments

OPERATION = "Routes Pipeline"
ROUTES_DOWNLOADER = WORKERS_DIR / "downloader" / "route-download.py"
ROUTE_CLEANER = WORKERS_DIR / "cleaner" / "route-cleaner.py"


def parse_args(args=None):
    parser = academic_year_parser(
        "Download and process the GTFS routes of an academic year (Sep-Apr)."
    )
    return parser.parse_args(args)


def first_failure(year):
    """Run the steps in order and return the first one that failed, or None."""
    arguments = year_arguments(year)
    routes_csv = ROUTES_DIRS["processed"] / routes_filename(year)
    steps = [
        (lambda: run_script(ROUTES_DOWNLOADER, arguments) == 0, f"Routes download ({year})"),
        (lambda: run_script(ROUTE_CLEANER, arguments) == 0, f"Routes clean ({year})"),
        (lambda: require_file(routes_csv), missing_file_error(routes_csv)),
    ]
    for succeeded, failure in steps:
        if not succeeded():
            return failure
    return None


def main(args=None):
    year = parse_args(args).year
    failure = first_failure(year)
    return report_steps(
        OPERATION,
        [failure] if failure else [],
        f"academic year {year}-{year + 1} was processed successfully.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
