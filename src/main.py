#!/usr/bin/env python3
"""Interactive command-line entry point for the transit/weather/pass-up pipeline.

Run from anywhere with:

    python src/main.py

The menu runs the exporter, validator and deleter scripts as separate processes.
Each prints one line per thing it produces (a month, an academic year, a
dataset): either that it succeeded, or the first step that failed and why.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
PACKAGE_DIR = SRC_DIR / "transit-weather-data-pipeline"
WORKERS_DIR = PACKAGE_DIR / "workers"
EXPORTER_DIR = WORKERS_DIR / "exporter"
VALIDATOR_DIR = WORKERS_DIR / "validator"
DELETER_DIR = WORKERS_DIR / "deleter"
UNUSED_DATA_DELETER = DELETER_DIR / "unused-data-deleter.py"
sys.path.insert(0, str(PACKAGE_DIR / "packages"))

from utils.banner import banner, pipe, status_line  # noqa: E402
from utils.reporting import report_cancelled, report_failure, report_mistake  # noqa: E402
from utils.terminal import BOLD, GREEN, RED, paint  # noqa: E402

# Deleting is not reversible, so it is chosen by typing the whole word and then confirmed.
DELETE_CHOICE = "delete"
YES = "yes"
NO = "no"

# Downloading also cleans: every exporter downloads and then cleans its data.
DOWNLOAD_STAGES = ("Download", "Clean")
VALIDATION_STAGES = ("Validate",)
DELETE_STAGES = ("Delete",)

HELP_TEXT = """
================================================================================
Menu options
------------
[d] Download data for a year range.
[v] Validate data for a year range.
[delete] Delete unused data (type the whole word, then confirm).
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
Deletes every file under data/ except data/db/: the raw downloads, intermediate
staging files and processed files, for every year. It frees disk space;
re-downloading a year fetches, stages and processes its files again. Validation is not
checked first, so validate after downloading, then delete. Use at your own
risk: the deleted files cannot be recovered. It asks you to confirm first.

Messages
--------
Green lines say an action completed. Red lines say something didn't: a step
that failed, an answer that can't be used, or an action that was declined.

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
schema in src/transit-weather-data-pipeline/packages/contract/schema.sql.
  Final files: data/db/<Table>.csv and monthly shards data/db/<Table>-YYYY-MM.csv

Files are organized under data/raw (downloaded source files), data/staging
(intermediate files), data/processed (final files), and data/db (database
tables). Only data/db is needed after downloading.
================================================================================
"""


def run_script(script: Path, args: list[str], label: str) -> bool:
    if not script.exists():
        report_failure(label, f"script not found: {script}")
        return False
    try:
        result = subprocess.run([sys.executable, str(script), *args], cwd=PROJECT_ROOT)
    except OSError as error:
        report_failure(label, f"could not run {script.name}: {error}")
        return False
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
    while True:
        try:
            return parse_year_range(
                ask("Academic year range (e.g. 2022-2024): ")
            )
        except ValueError as error:
            report_mistake("Invalid year range", str(error))


def confirm(warning: str) -> bool:
    print(warning)
    answer = ask(f"Continue? ({YES}/{NO}): ").lower()
    while answer not in (YES, NO):
        report_mistake("Invalid answer", f"Type {YES} or {NO}.")
        answer = ask(f"Continue? ({YES}/{NO}): ").lower()
    return answer == YES


def start_stage(stages: tuple[str, ...], heading: str) -> None:
    print(f"\n{pipe(active=stages)}\n {paint(heading, BOLD)}\n", flush=True)


def finish_stage(operation: str, succeeded: bool) -> None:
    if succeeded:
        print(f"\n{operation} {paint('completed successfully', GREEN)}.")
    else:
        print(f"\n{operation} {paint('completed with failures', BOLD, RED)}; see the Failure lines above.")


def run_script_suite(
    operation: str,
    scripts: list[tuple[str, Path, bool]],
    start_year: int,
    end_year: int,
    stages: tuple[str, ...] = (),
) -> bool:
    start_stage(stages, f"{operation} for academic-year range {start_year}-{end_year}")
    succeeded = True
    for label, script, year_specific in scripts:
        years = range(start_year, end_year) if year_specific else (None,)
        for year in years:
            arguments = [] if year is None else [str(year)]
            succeeded = run_script(script, arguments, label) and succeeded
    finish_stage(operation, succeeded)
    return succeeded


def run_exporters(start_year: int, end_year: int) -> bool:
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
        DOWNLOAD_STAGES,
    )


def run_validators(start_year: int, end_year: int) -> bool:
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
        VALIDATION_STAGES,
    )


def download_flow() -> None:
    start_year, end_year = ask_year_range()
    run_exporters(start_year, end_year)
    print(status_line())


def validation_flow() -> None:
    start_year, end_year = ask_year_range()
    run_validators(start_year, end_year)


def delete_flow() -> bool:
    start_stage(DELETE_STAGES, "Deleting unused data (everything under data/ except data/db)")
    if not confirm("This deletes every file under data/ except data/db/; deleted files can't be recovered."):
        report_cancelled()
        return False
    succeeded = run_script(UNUSED_DATA_DELETER, [], "Unused Data Deleter")
    finish_stage("Delete", succeeded)
    print(status_line())
    return succeeded


def main() -> int:
    print(banner())

    try:
        while True:
            print("\n[d] Download data")
            print("[v] Validate data")
            print(f"[{DELETE_CHOICE}] Delete unused data (everything except data/db)")
            print("[h] Help")
            print("[q] Quit")
            choice = ask("> ").lower()
            while not choice:
                choice = ask("> ").lower()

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
                report_mistake("Unknown option", f"{choice!r}. Enter d, v, {DELETE_CHOICE}, h, or q.")
    except KeyboardInterrupt:
        print("\n" + paint("Interrupted.", RED))
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
