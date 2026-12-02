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
from utils.files import file_step
from utils.months import academic_year_label
from utils.paths import NEIGHBORHOOD_DIRS, STOPS_DIRS
from utils.reporting import exit_code, report_outcome
from utils.scripts import first_failure, run_script, step_failure, year_arguments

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


def year_failure(year):
    arguments = year_arguments(year)
    stops_csv = STOPS_DIRS["staging"] / stops_filename(year)
    merged_csv = STOPS_DIRS["processed"] / merged_stops_filename(year)
    return first_failure([
        lambda: step_failure("download", run_script(STOPS_DOWNLOADER, arguments)),
        lambda: step_failure("clean", run_script(STOPS_CLEANER, arguments)),
        lambda: file_step("clean", stops_csv),
        lambda: file_step("neighborhood merge", NEIGHBORHOODS_CSV),
        lambda: step_failure("neighborhood merge", run_script(STOP_NEIGHBORHOOD_MERGER, arguments)),
        lambda: file_step("neighborhood merge", merged_csv),
    ])


def main(args=None):
    year = parse_args(args).year
    return exit_code([report_outcome(OPERATION, academic_year_label(year), year_failure(year))])


if __name__ == "__main__":
    raise SystemExit(main())
