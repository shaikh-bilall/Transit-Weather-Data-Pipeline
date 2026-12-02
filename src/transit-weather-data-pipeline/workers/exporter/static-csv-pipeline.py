#!/usr/bin/env python3
"""Download the datasets that don't depend on the academic year (neighborhoods)."""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.filenames import NEIGHBORHOOD_FILENAME
from utils.files import file_step
from utils.paths import NEIGHBORHOOD_DIRS
from utils.reporting import exit_code, report_outcome
from utils.scripts import first_failure, run_script, step_failure

OPERATION = "Static CSV Pipeline"
NEIGHBORHOOD_DOWNLOADER = WORKERS_DIR / "downloader" / "neighborhood-download.py"
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME


def neighborhoods_failure():
    return first_failure([
        lambda: step_failure("download", run_script(NEIGHBORHOOD_DOWNLOADER, [])),
        lambda: file_step("download", NEIGHBORHOODS_CSV),
    ])


def main():
    return exit_code([report_outcome(OPERATION, NEIGHBORHOODS_CSV.name, neighborhoods_failure())])


if __name__ == "__main__":
    raise SystemExit(main())
