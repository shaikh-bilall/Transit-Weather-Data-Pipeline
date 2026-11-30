#!/usr/bin/env python3
"""Download the static CSV dataset (neighborhoods).

Stops and routes depend on the academic year; stops-pipeline.py and
routes-pipeline.py handle them.
"""

import subprocess
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = PIPELINE_DIR.parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
NEIGHBORHOOD_DOWNLOADER = PACKAGE_DIR / "downloader" / "neighborhood-download.py"
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    NEIGHBORHOOD_DIRS,
    NEIGHBORHOOD_FILENAME,
    require_file,
    report_failure,
    report_success,
)

NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME


def run_script(script, arguments, label):
    """Run one downloader and return its exit code."""
    command = [sys.executable, str(script), *arguments]
    try:
        result = subprocess.run(command, cwd=PROJECT_ROOT)
    except OSError:
        return 1
    return result.returncode


def main():
    """Download the static dataset."""
    failures = []

    neighborhood_label = "Neighborhood download"
    if run_script(NEIGHBORHOOD_DOWNLOADER, [], neighborhood_label) != 0:
        failures.append(neighborhood_label)
    elif not require_file(NEIGHBORHOODS_CSV, "Neighborhood downloader output"):
        failures.append("Neighborhood dataset missing")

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