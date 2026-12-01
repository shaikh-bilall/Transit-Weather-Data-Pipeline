#!/usr/bin/env python3
"""Download the datasets that don't depend on the academic year (neighborhoods)."""

import sys
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.filenames import NEIGHBORHOOD_FILENAME
from utils.files import require_file
from utils.paths import NEIGHBORHOOD_DIRS
from utils.reporting import report_steps
from utils.scripts import run_script

OPERATION = "Static CSV Pipeline"
NEIGHBORHOOD_DOWNLOADER = WORKERS_DIR / "downloader" / "neighborhood-download.py"
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME


def download_neighborhoods(failures):
    if run_script(NEIGHBORHOOD_DOWNLOADER, []) != 0:
        failures.append("Neighborhood download")
    elif not require_file(NEIGHBORHOODS_CSV):
        failures.append("Neighborhood dataset missing")


def main():
    failures = []
    download_neighborhoods(failures)
    return report_steps(OPERATION, failures, "static datasets were processed successfully.")


if __name__ == "__main__":
    raise SystemExit(main())
