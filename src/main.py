#!/usr/bin/env python3
"""Interactive command-line entry point for the transit/weather/pass-up pipeline.

Run from anywhere with:

    python src/main.py

The CLI orchestrates the existing exporter and validator scripts. It does not
modify them; it selects the scripts to run and reports their status.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
PACKAGE_DIR = SRC_DIR / "transit-weather-data-pipeline"
EXPORTER_DIR = PACKAGE_DIR / "exporter"
VALIDATOR_DIR = PACKAGE_DIR / "validator"
DELETER_DIR = PACKAGE_DIR / "deleter"
UNUSED_DATA_DELETER = DELETER_DIR / "unused-data-deleter.py"

# Deleting is not reversible, so it is chosen by typing the whole word.
DELETE_CHOICE = "delete"

HELP_TEXT = """
================================================================================
Menu options
------------
[d] Download data for a year range.
[v] Validate data for a year range.
[delete] Delete unused data (type the whole word).
[h] Show this help.
[q] Quit.

Download
--------
Downloads the available data for the year range you enter.

Validation
----------
Checks the data for the year range you enter and reports any problems.

Delete unused data
------------------
Deletes every file under data/ except data/processed/ and data/db/: the raw
downloads and intermediate staging files, for every year. It frees disk space;
re-downloading a year fetches and stages its files again. Validation is not
checked first, so validate after downloading, then delete. Use at your own
risk: the deleted files cannot be recovered.

Year range
----------
After choosing Download or Validate, enter a range as yyyy-yyyy. Each year is
the starting year of an academic year (September through the following April).
The first year is included and the second year is excluded. For example,
2022-2024 covers the academic years starting in 2022 and 2023.

Data covered
------------
Weather (Environment Canada, Winnipeg station 27174) includes hourly
observations and daily snow-on-ground data for September-April.
  Final files: data/processed/weather/Hourly-Weather-<Mon>-<Year>-With-Snow.csv

Transit (Winnipeg Open Data) contains monthly on-time performance data.
  Final files: data/processed/transit/Transit-<Month>-<Year>.csv

Stops (Winnipeg Transit GTFS) are the union of each academic year's archives
(previous Summer, Fall and next Summer schedules), matched to neighborhoods.
  Final files: data/processed/stops/Stops-With-Neighborhoods-<Year>.csv

Routes (Winnipeg Transit GTFS) are each route's trip destinations (headsigns),
unioned over the same archives as the stops.
  Final files: data/processed/routes/Routes-<Year>.csv

Pass-up data contains transit pass-up information matched to neighborhoods.
  Final files: data/processed/passup/PassUp-<Mon>-<Year>-by-Neighborhood.csv

Database tables are written last, one CSV per table, shaped by the database
project's schema.sql (Transit-Weather-DB-Interface/src/main/resources/).
  Final files: data/db/<Table>.csv and monthly shards data/db/<Table>-YYYY-MM.csv

Files are organized under data/raw (downloaded source files), data/staging
(intermediate files), data/processed (final files), and data/db (database
tables). Only data/processed and data/db are needed after downloading.
================================================================================
"""


def run_script(script: Path, args: list[str], label: str) -> bool:
    """Run an existing pipeline script from the project root."""
    if not script.exists():
        print(f"\n  Error: script not found: {display_path(script)}")
        return False

    print(f"\n> {label}")
    print(f"  {script.name} {' '.join(args)}")

    try:
        result = subprocess.run(
            [sys.executable, str(script), *args],
            cwd=PROJECT_ROOT,
        )
    except OSError as error:
        print(f"  Error: could not run {script.name}: {error}")
        return False

    if result.returncode != 0:
        print(f"  {label} failed (exit code {result.returncode}).")
    return result.returncode == 0


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


def parse_year_range(value: str) -> tuple[int, int]:
    """Parse an inclusive-exclusive range of academic-year starting years."""
    value = value.strip()
    if (
        len(value) != 9
        or value[4] != "-"
        or not value[:4].isdigit()
        or not value[5:].isdigit()
    ):
        raise ValueError("Enter a year range as yyyy-yyyy, for example 2022-2024.")

    start_year, end_year = int(value[:4]), int(value[5:])
    if start_year > end_year:
        raise ValueError("The first year must not be later than the second year.")
    return start_year, end_year


def ask_year_range() -> tuple[int, int]:
    """Prompt until the user enters a valid inclusive-exclusive year range."""
    while True:
        try:
            return parse_year_range(
                ask("Academic year range (e.g. 2022-2024): ")
            )
        except ValueError as error:
            print(f"  Invalid year range: {error}")


def run_script_suite(
    operation: str,
    scripts: list[tuple[str, Path, bool]],
    start_year: int,
    end_year: int,
) -> bool:
    """Run each year-independent or year-specific script in the given order."""
    failures = []
    print(f"\n{operation} for academic-year range {start_year}-{end_year}")

    for label, script, year_specific in scripts:
        years = range(start_year, end_year) if year_specific else (None,)
        for year in years:
            arguments = [] if year is None else [str(year)]
            run_label = label if year is None else f"{label} ({year})"
            if not run_script(script, arguments, run_label):
                failures.append(run_label)

    if failures:
        print(f"\n{operation} completed with {len(failures)} failure(s):")
        for failure in failures:
            print(f"  - {failure}")
        return False

    print(f"\n{operation} completed successfully.")
    return True


def run_exporters(start_year: int, end_year: int) -> bool:
    """Run every exporter in static, transit, weather, pass-up, and database order."""
    return run_script_suite(
        "Download",
        [
            ("Static exporter", EXPORTER_DIR / "static-csv-pipeline.py", False),
            ("Stops exporter", EXPORTER_DIR / "stops-pipeline.py", True),
            ("Routes exporter", EXPORTER_DIR / "routes-pipeline.py", True),
            ("Transit exporter", EXPORTER_DIR / "transit-pipeline.py", True),
            ("Weather exporter", EXPORTER_DIR / "weather-pipeline.py", True),
            ("Pass-up exporter", EXPORTER_DIR / "passup-pipeline.py", True),
            ("Database CSV exporter", EXPORTER_DIR / "db-csv-pipeline.py", True),
        ],
        start_year,
        end_year,
    )


def run_validators(start_year: int, end_year: int) -> bool:
    """Run every validator in static, transit, weather, pass-up, and database order."""
    return run_script_suite(
        "Validation",
        [
            ("Static validator", VALIDATOR_DIR / "static-csv-validator.py", False),
            ("Stops validator", VALIDATOR_DIR / "stops-validator.py", True),
            ("Routes validator", VALIDATOR_DIR / "routes-validator.py", True),
            ("Transit validator", VALIDATOR_DIR / "transit-validator.py", True),
            ("Weather validator", VALIDATOR_DIR / "weather-validator.py", True),
            ("Pass-up validator", VALIDATOR_DIR / "passup-validator.py", True),
            ("Database CSV validator", VALIDATOR_DIR / "db-csv-validator.py", True),
        ],
        start_year,
        end_year,
    )


def download_flow() -> None:
    """Prompt for a year range and run all exporters."""
    start_year, end_year = ask_year_range()
    run_exporters(start_year, end_year)


def validation_flow() -> None:
    """Prompt for a year range and run all validators."""
    start_year, end_year = ask_year_range()
    run_validators(start_year, end_year)


def delete_flow() -> bool:
    """Delete every file under data/ except data/processed and data/db."""
    print("\nDeleting unused data (everything under data/ except data/processed and data/db)")
    return run_script(UNUSED_DATA_DELETER, [], "Unused data deleter")


def main() -> int:
    """Run the interactive download, validation, and help menu."""
    print("Transit & Weather Data Pipeline")
    print("=" * 32)

    try:
        while True:
            print("\n[d] Download data")
            print("[v] Validate data")
            print(f"[{DELETE_CHOICE}] Delete unused data (raw and staging files)")
            print("[h] Help")
            print("[q] Quit")
            choice = ask("> ").lower()

            if not choice:
                continue
            if choice == "d":
                download_flow()
            elif choice == "v":
                validation_flow()
            elif choice == DELETE_CHOICE:
                delete_flow()
            elif choice == "h":
                print(HELP_TEXT)
            elif choice in ("q", "quit", "exit"):
                print("Goodbye.")
                return 0
            else:
                print(f"  Unknown option: {choice!r}. Enter d, v, {DELETE_CHOICE}, h, or q.")
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
