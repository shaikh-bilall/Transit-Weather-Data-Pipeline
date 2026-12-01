#!/usr/bin/env python3
"""Download, clean and match an academic year's GTFS stops to neighborhoods.

Runs after the static exporter, which downloads the neighborhoods.
"""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import NEIGHBORHOOD_FILENAME, merged_stops_filename, stops_filename
from utils.files import missing_file_error, require_file
from utils.paths import NEIGHBORHOOD_DIRS, STOPS_DIRS
from utils.reporting import report_steps
from utils.scripts import run_script, year_arguments

OPERATION = "Stops Pipeline"
STOPS_DOWNLOADER = WORKERS_DIR / "downloader" / "stops-download.py"
STOPS_CLEANER = WORKERS_DIR / "cleaner" / "stops-cleaner.py"
STOP_NEIGHBORHOOD_MERGER = WORKERS_DIR / "merger" / "stop-neighborhood-merger.py"
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME


def parse_args(args=None):
    parser = academic_year_parser(
        "Download and process the GTFS stops of an academic year (Sep-Apr)."
    )
    return parser.parse_args(args)


def first_failure(year):
    """Run the steps in order and return the first one that failed, or None."""
    arguments = year_arguments(year)
    stops_csv = STOPS_DIRS["staging"] / stops_filename(year)
    merged_csv = STOPS_DIRS["processed"] / merged_stops_filename(year)
    steps = [
        (lambda: run_script(STOPS_DOWNLOADER, arguments) == 0, f"Stops download ({year})"),
        (lambda: run_script(STOPS_CLEANER, arguments) == 0, f"Stops clean ({year})"),
        (lambda: require_file(stops_csv), missing_file_error(stops_csv)),
        (lambda: require_file(NEIGHBORHOODS_CSV), missing_file_error(NEIGHBORHOODS_CSV)),
        (lambda: run_script(STOP_NEIGHBORHOOD_MERGER, arguments) == 0, f"Stop-neighborhood merge ({year})"),
        (lambda: require_file(merged_csv), missing_file_error(merged_csv)),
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
