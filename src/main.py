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
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
PACKAGE_DIR = SRC_DIR / "transit-weather-data-pipeline"
DOWNLOADER_DIR = PACKAGE_DIR / "downloader"
CLEANER_DIR = PACKAGE_DIR / "cleaner"
EXPORTER_DIR = PACKAGE_DIR / "exporter"
VALIDATOR_DIR = PACKAGE_DIR / "validator"

sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    MONTH_ABBR,
    MONTH_FULL,
    MONTH_NAMES,
    MONTH_TO_SEASON,
    PASSUP_DIRS,
    TRANSIT_DIRS,
    WEATHER_DIRS,
    WEATHER_DAILY_DIRS,
    WEATHER_HOURLY_DIRS,
)

DOWNLOAD_DATASET_CHOICES = {
    "w": "weather",
    "t": "transit",
    "p": "passup",
    "b": "both",
}
DOWNLOAD_PERIOD_CHOICES = {"m": "month", "a": "academic"}
MONTH_ALIASES = {**MONTH_NAMES, "sept": 9}

RAW_WEATHER_DAILY = WEATHER_DAILY_DIRS["raw"]
RAW_WEATHER_HOURLY = WEATHER_HOURLY_DIRS["raw"]
RAW_TRANSIT = TRANSIT_DIRS["raw"]
RAW_PASSUP = PASSUP_DIRS["raw"]
STAGING_WEATHER_DAILY = WEATHER_DAILY_DIRS["staging"]
STAGING_WEATHER_HOURLY = WEATHER_HOURLY_DIRS["staging"]
STAGING_TRANSIT = TRANSIT_DIRS["staging"]
STAGING_PASSUP = PASSUP_DIRS["staging"]
PROCESSED_WEATHER = WEATHER_DIRS["processed"]
PROCESSED_TRANSIT = TRANSIT_DIRS["processed"]
PROCESSED_PASSUP = PASSUP_DIRS["processed"]

# The daily weather cleaner and merger only map Fall (Sep-Dec) and Winter
# (Jan-Apr), so the merged weather output is only available for these months.
WEATHER_MONTHS = {
    number
    for number, abbreviation in MONTH_ABBR.items()
    if abbreviation in MONTH_TO_SEASON
}

HELP_TEXT = """
Menu options
------------
[d] Download data for a year range.
[v] Validate data for a year range.
[h] Show this help.
[q] Quit.

Download
--------
Downloads the available data for the year range you enter.

Validation
----------
Checks the data for the year range you enter and reports any problems.

Year range
----------
After choosing Download or Validate, enter a range as yyyy-yyyy. Each year is
the starting year of an academic year (September through the following April),
and both years in the range are included. For example, 2022-2024 covers the
academic years starting in 2022, 2023, and 2024.

Data covered
------------
Weather (Environment Canada, Winnipeg station 27174) includes hourly
observations and daily snow-on-ground data for September-April.
  Final files: data/processed/weather/Hourly-Weather-<Mon>-<Year>-With-Snow.csv

Transit (Winnipeg Open Data) contains monthly on-time performance data.
  Final files: data/processed/transit/Transit-<Month>-<Year>.csv

Pass-up data contains transit pass-up information matched to neighborhoods.
  Final files: data/processed/passup/PassUp-<Mon>-<Year>-by-Neighborhood.csv

Files are organized under data/raw (downloaded source files), data/staging
(intermediate files), and data/processed (final files).
"""


@dataclass
class RunReport:
    """Files and failures produced by one dataset/period pipeline."""

    title: str
    final_files: list[Path] = field(default_factory=list)
    supporting_files: list[Path] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    def add_failure(self, message: str) -> None:
        if message not in self.failures:
            self.failures.append(message)


@dataclass
class WeatherMonthEntry:
    """Expected paths for one month of weather data."""

    year: int
    month: int
    abbreviation: str
    daily_year: int
    final: Path
    hourly_staging: Path
    daily_season: Path


@dataclass
class TransitMonthEntry:
    """Expected paths for one month of transit data."""

    year: int
    month: int
    final: Path
    staging: Path
    raw_zip: Path


@dataclass
class PassupMonthEntry:
    """Expected staging and final paths for one month of pass-up data."""

    year: int
    month: int
    abbreviation: str
    staging: Path
    final: Path


def display_path(path: Path) -> str:
    """Return a project-relative path when possible."""
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def snapshot_file_metadata(directory: Path) -> dict[Path, tuple[int, int]]:
    if not directory.exists():
        return {}
    return {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in directory.rglob("*")
        if path.is_file()
    }


def snapshot_files() -> dict[Path, tuple[int, int]]:
    """Record size and modification time for every file under data/."""
    return snapshot_file_metadata(PROJECT_ROOT / "data")


def file_status(path: Path, before: dict[Path, tuple[int, int]]) -> str:
    """Describe how a file changed since the snapshot."""
    if not path.exists():
        return "missing"
    current = (path.stat().st_size, path.stat().st_mtime_ns)
    if path not in before:
        return "new"
    if before[path] != current:
        return "updated"
    return "already present"


def find_one(directory: Path, pattern: str) -> Path | None:
    """Return the first matching file, or None."""
    if not directory.exists():
        return None
    matches = sorted(path for path in directory.glob(pattern) if path.is_file())
    return matches[0] if matches else None


def add_supporting(report: RunReport, *paths: Path | None) -> None:
    """Record existing supporting files without duplicates."""
    for path in paths:
        if path is not None and path.exists() and path not in report.supporting_files:
            report.supporting_files.append(path)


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
    """Parse an inclusive range of academic-year starting years."""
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
    """Prompt until the user enters a valid inclusive academic-year range."""
    while True:
        try:
            return parse_year_range(
                ask("Academic year range (e.g. 2022-2024): ")
            )
        except ValueError as error:
            print(f"  Invalid year range: {error}")


def ask_choice(prompt: str, choices: dict[str, str]) -> str:
    while True:
        answer = ask(prompt).lower()
        if not answer:
            continue
        if answer in choices:
            return choices[answer]
        options = ", ".join(choices)
        print(f"  Invalid choice: {answer!r}. Enter one of: {options}.")


def ask_year(prompt: str, minimum: int, maximum: int) -> int:
    while True:
        raw = ask(prompt)
        try:
            year = int(raw)
        except ValueError:
            print("  Please enter a year as a number, e.g. 2024.")
            continue
        if minimum <= year <= maximum:
            return year
        print(f"  Year must be between {minimum} and {maximum}.")


def ask_month() -> int:
    while True:
        raw = ask("Month (1-12 or name, e.g. 3 or Mar): ")
        key = raw.lower()
        if key in MONTH_ALIASES:
            return MONTH_ALIASES[key]
        try:
            month = int(raw)
        except ValueError:
            print("  Invalid month. Enter 1-12 or a name such as Mar or March.")
            continue
        if 1 <= month <= 12:
            return month
        print("  Month must be between 1 and 12.")


def ask_monthly_period(dataset: str) -> tuple[int, int, str]:
    """Ask for a year and month, returning the effective dataset selection."""
    today = date.today()

    while True:
        year = ask_year("Year (e.g. 2024): ", 1840, today.year)

        while True:
            month = ask_month()

            if (year, month) > (today.year, today.month):
                print(
                    "  That period is in the future. Choose an earlier month."
                )
                continue

            if dataset == "weather" and month not in WEATHER_MONTHS:
                print(
                    "  Weather output is only produced for September-April. "
                    "Choose a month in that range."
                )
                continue

            if dataset == "both" and month not in WEATHER_MONTHS:
                print(
                    "  Weather output is only produced for September-April; "
                    "continuing with transit only."
                )
                return year, month, "transit"

            return year, month, dataset


def academic_year_months(start_year: int) -> list[tuple[int, int]]:
    """Return the (year, month) pairs from September through April."""
    return [(start_year, month) for month in (9, 10, 11, 12)] + [
        (start_year + 1, month) for month in (1, 2, 3, 4)
    ]


def weather_academic_entries(start_year: int) -> list[WeatherMonthEntry]:
    entries = []
    for year, month in academic_year_months(start_year):
        abbreviation = MONTH_ABBR[month]
        season = MONTH_TO_SEASON[abbreviation]
        daily_year = start_year if season == "Fall" else start_year + 1
        entries.append(
            WeatherMonthEntry(
                year=year,
                month=month,
                abbreviation=abbreviation,
                daily_year=daily_year,
                final=(
                    PROCESSED_WEATHER
                    / f"Hourly-Weather-{abbreviation}-{year}-With-Snow.csv"
                ),
                hourly_staging=(
                    STAGING_WEATHER_HOURLY
                    / f"Hourly-Weather-{abbreviation}-{year}.csv"
                ),
                daily_season=(
                    STAGING_WEATHER_DAILY
                    / f"Daily-Weather-{season}-{daily_year}.csv"
                ),
            )
        )
    return entries


def transit_academic_entries(start_year: int) -> list[TransitMonthEntry]:
    entries = []
    for year, month in academic_year_months(start_year):
        entries.append(
            TransitMonthEntry(
                year=year,
                month=month,
                final=PROCESSED_TRANSIT / f"Transit-{MONTH_FULL[month]}-{year}.csv",
                staging=(
                    STAGING_TRANSIT
                    / f"on_time_performance_{year}_{month:02d}.csv"
                ),
                raw_zip=(
                    RAW_TRANSIT
                    / f"on_time_performance_{year}_{month:02d}.zip"
                ),
            )
        )
    return entries


def passup_academic_entries(start_year: int) -> list[PassupMonthEntry]:
    return [
        passup_month_entry(year, month)
        for year, month in academic_year_months(start_year)
    ]


def passup_month_entry(year: int, month: int) -> PassupMonthEntry:
    """Return expected staging and final paths for one pass-up month."""
    abbreviation = MONTH_ABBR[month]
    staging = STAGING_PASSUP / f"PassUp-{abbreviation}-{year}.csv"
    return PassupMonthEntry(
        year=year,
        month=month,
        abbreviation=abbreviation,
        staging=staging,
        final=PROCESSED_PASSUP / f"{staging.stem}-by-Neighborhood.csv",
    )


def run_weather_month(year: int, month: int, report: RunReport) -> None:
    """Download, clean, and merge one month of weather data."""
    abbreviation = MONTH_ABBR[month]
    season = MONTH_TO_SEASON[abbreviation]
    final_path = (
        PROCESSED_WEATHER
        / f"Hourly-Weather-{abbreviation}-{year}-With-Snow.csv"
    )
    hourly_staging = (
        STAGING_WEATHER_HOURLY / f"Hourly-Weather-{abbreviation}-{year}.csv"
    )
    daily_season = (
        STAGING_WEATHER_DAILY / f"Daily-Weather-{season}-{year}.csv"
    )
    daily_fall = STAGING_WEATHER_DAILY / f"Daily-Weather-Fall-{year}.csv"
    daily_winter = STAGING_WEATHER_DAILY / f"Daily-Weather-Winter-{year}.csv"

    report.final_files.append(final_path)

    if not run_script(
        DOWNLOADER_DIR / "daily-weather-download.py",
        ["--year", str(year)],
        f"Daily weather download ({year})",
    ):
        report.add_failure(f"Daily weather download failed for {year}.")

    if not run_script(
        DOWNLOADER_DIR / "hourly-weather-download.py",
        ["--year", str(year), "--month", str(month)],
        f"Hourly weather download ({abbreviation}-{year})",
    ):
        report.add_failure(
            f"Hourly weather download failed for {abbreviation}-{year}."
        )

    daily_raw = find_one(RAW_WEATHER_DAILY, f"*_{year}_P1D.csv")
    hourly_raw = find_one(
        RAW_WEATHER_HOURLY, f"*_{month:02d}-{year}_P1H.csv"
    )
    add_supporting(
        report, daily_raw, hourly_raw, daily_fall, daily_winter, hourly_staging
    )

    if daily_raw is None:
        report.add_failure(f"Daily weather file is missing for {year}.")
    elif not run_script(
        CLEANER_DIR / "daily-weather-cleaner.py",
        ["--input-filename", daily_raw.name],
        f"Daily weather cleaner ({year})",
    ):
        report.add_failure(f"Daily weather cleaner failed for {year}.")

    if hourly_raw is None:
        report.add_failure(
            f"Hourly weather file is missing for {abbreviation}-{year}."
        )
    elif not run_script(
        CLEANER_DIR / "hourly-weather-cleaner.py",
        ["--input-filename", hourly_raw.name],
        f"Hourly weather cleaner ({abbreviation}-{year})",
    ):
        report.add_failure(
            f"Hourly weather cleaner failed for {abbreviation}-{year}."
        )

    if not hourly_staging.exists():
        report.add_failure(
            f"Cannot merge weather data: {hourly_staging.name} is missing."
        )
    elif not daily_season.exists():
        report.add_failure(
            f"Cannot merge weather data: {daily_season.name} is missing."
        )
    elif not run_script(
        CLEANER_DIR / "hourly-daily-weather-merger.py",
        ["--daily-filename", daily_season.name],
        f"Weather merger ({abbreviation}-{year})",
    ):
        report.add_failure(
            f"Weather merger failed for {abbreviation}-{year}."
        )

    add_supporting(
        report, daily_raw, hourly_raw, daily_fall, daily_winter, hourly_staging
    )


def run_transit_month(year: int, month: int, report: RunReport) -> None:
    """Download and clean one month of transit data."""
    month_name = MONTH_FULL[month]
    final_path = PROCESSED_TRANSIT / f"Transit-{month_name}-{year}.csv"
    staging_csv = (
        STAGING_TRANSIT / f"on_time_performance_{year}_{month:02d}.csv"
    )
    raw_zip = RAW_TRANSIT / f"on_time_performance_{year}_{month:02d}.zip"

    report.final_files.append(final_path)

    if not run_script(
        DOWNLOADER_DIR / "monthly-transit-download.py",
        ["--year", str(year), "--month", str(month)],
        f"Transit download ({month_name}-{year})",
    ):
        report.add_failure(f"Transit download failed for {month_name}-{year}.")

    add_supporting(report, raw_zip, staging_csv)

    if not staging_csv.exists():
        report.add_failure(
            f"Transit staging CSV is missing for {month_name}-{year}."
        )
    elif not run_script(
        CLEANER_DIR / "transit-cleaner.py",
        ["--input-filename", staging_csv.name],
        f"Transit cleaner ({month_name}-{year})",
    ):
        report.add_failure(
            f"Transit cleaner failed for {month_name}-{year}."
        )


def run_passup(year: int, report: RunReport, month: int | None = None) -> None:
    """Run the pass-up academic pipeline or process one calendar month."""
    if month is None:
        entries = passup_academic_entries(year)
        report.final_files.extend(entry.final for entry in entries)
        report.notes.append(
            f"Pass-up source: {display_path(RAW_PASSUP)}; "
            f"monthly intermediates: {display_path(STAGING_PASSUP)}"
        )
        if not run_script(
            EXPORTER_DIR / "passup-pipeline.py",
            [str(year)],
            f"Pass-up pipeline ({year}-{year + 1})",
        ):
            report.add_failure(
                f"Pass-up pipeline failed for academic year {year}-{year + 1}."
            )
        snapshots = (
            sorted(RAW_PASSUP.glob("Transit_Pass-ups_????????.csv"))
            if RAW_PASSUP.exists()
            else []
        )
        add_supporting(report, snapshots[-1] if snapshots else None)
        add_supporting(report, *(entry.staging for entry in entries))
        return

    abbreviation = MONTH_ABBR[month]
    month_entry = passup_month_entry(year, month)
    report.final_files.append(month_entry.final)

    if not run_script(
        DOWNLOADER_DIR / "passup-download.py",
        ["--year", str(year), "--month", str(month)],
        f"Pass-up download ({abbreviation}-{year})",
    ):
        report.add_failure(f"Pass-up download failed for {abbreviation}-{year}.")

    snapshots = (
        sorted(RAW_PASSUP.glob("Transit_Pass-ups_????????.csv"))
        if RAW_PASSUP.exists()
        else []
    )
    add_supporting(report, snapshots[-1] if snapshots else None)

    if not run_script(
        CLEANER_DIR / "passup-cleaner.py",
        ["--year", str(year), "--month", str(month)],
        f"Pass-up cleaner ({abbreviation}-{year})",
    ):
        report.add_failure(f"Pass-up cleaner failed for {abbreviation}-{year}.")

    if not run_script(
        CLEANER_DIR / "passup-neighborhood-merger.py",
        ["--input-filename", month_entry.staging.name],
        f"Pass-up neighborhood merger ({abbreviation}-{year})",
    ):
        report.add_failure(
            f"Pass-up neighborhood merger failed for {abbreviation}-{year}."
        )
    add_supporting(report, month_entry.staging)


def run_weather_academic(start_year: int, report: RunReport) -> None:
    """Download, clean, and merge a full academic year of weather data."""
    entries = weather_academic_entries(start_year)
    report.final_files.extend(entry.final for entry in entries)
    report.notes.extend(
        [
            f"Raw downloads: {display_path(RAW_WEATHER_DAILY)}, "
            f"{display_path(RAW_WEATHER_HOURLY)}",
            f"Cleaned intermediates: {display_path(STAGING_WEATHER_DAILY)}, "
            f"{display_path(STAGING_WEATHER_HOURLY)}",
        ]
    )

    if not run_script(
        EXPORTER_DIR / "weather-pipeline.py",
        [str(start_year)],
        f"Weather pipeline ({start_year}-{start_year + 1})",
    ):
        report.add_failure(
            f"Weather pipeline failed for academic year {start_year}-{start_year + 1}."
        )

    daily_sources = [
        find_one(RAW_WEATHER_DAILY, f"*_{daily_year}_P1D.csv")
        for daily_year in (start_year, start_year + 1)
    ]
    hourly_sources = [
        find_one(RAW_WEATHER_HOURLY, f"*_{entry.month:02d}-{entry.year}_P1H.csv")
        for entry in entries
    ]
    daily_intermediates = list(dict.fromkeys(entry.daily_season for entry in entries))
    add_supporting(
        report,
        *daily_sources,
        *hourly_sources,
        *daily_intermediates,
        *(entry.hourly_staging for entry in entries),
    )


def run_transit_academic(start_year: int, report: RunReport) -> None:
    """Download and clean a full academic year of transit data."""
    entries = transit_academic_entries(start_year)
    report.final_files.extend(entry.final for entry in entries)
    report.notes.extend(
        [
            f"Raw downloads: {display_path(RAW_TRANSIT)}",
            f"Cleaned intermediates: {display_path(STAGING_TRANSIT)}",
        ]
    )

    if not run_script(
        EXPORTER_DIR / "transit-pipeline.py",
        [str(start_year)],
        f"Transit pipeline ({start_year}-{start_year + 1})",
    ):
        report.add_failure(
            f"Transit pipeline failed for academic year {start_year}-{start_year + 1}."
        )

    add_supporting(
        report,
        *(entry.raw_zip for entry in entries),
        *(entry.staging for entry in entries),
    )


def print_summary(
    reports: list[RunReport], before: dict[Path, tuple[int, int]]
) -> None:
    """Print the final file locations and any failures."""
    print()
    print("=" * 60)
    print("Run Summary")
    print("=" * 60)

    for report in reports:
        print(f"\n{report.title}")

        if report.final_files:
            heading = "Final output" if len(report.final_files) == 1 else "Final outputs"
            print(f"  {heading}:")
            for path in report.final_files:
                print(f"    {display_path(path)} ({file_status(path, before)})")

        if report.supporting_files:
            print("  Supporting files:")
            for path in report.supporting_files:
                print(f"    {display_path(path)} ({file_status(path, before)})")

        if report.notes:
            print("  Locations:")
            for note in report.notes:
                print(f"    {note}")

        if report.failures:
            print("  Status: FAILED")
            for failure in report.failures:
                print(f"    - {failure}")
        else:
            print("  Status: completed")

    failures = [failure for report in reports for failure in report.failures]
    print()
    if failures:
        print(
            f"{len(failures)} stage(s) failed. Review the messages above "
            "and rerun."
        )
    else:
        print("All requested data is available at the paths above.")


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
        years = range(start_year, end_year + 1) if year_specific else (None,)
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
    """Run every exporter in static, transit, weather, and pass-up order."""
    return run_script_suite(
        "Download",
        [
            ("Static exporter", EXPORTER_DIR / "static-csv-pipeline.py", False),
            ("Transit exporter", EXPORTER_DIR / "transit-pipeline.py", True),
            ("Weather exporter", EXPORTER_DIR / "weather-pipeline.py", True),
            ("Pass-up exporter", EXPORTER_DIR / "passup-pipeline.py", True),
        ],
        start_year,
        end_year,
    )


def run_validators(start_year: int, end_year: int) -> bool:
    """Run every validator in static, transit, weather, and pass-up order."""
    return run_script_suite(
        "Validation",
        [
            ("Static validator", VALIDATOR_DIR / "static-csv-validator.py", False),
            ("Transit validator", VALIDATOR_DIR / "transit-validator.py", True),
            ("Weather validator", VALIDATOR_DIR / "weather-validator.py", True),
            ("Pass-up validator", VALIDATOR_DIR / "passup-validator.py", True),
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


def main() -> int:
    """Run the interactive download, validation, and help menu."""
    print("Transit & Weather Data Pipeline")
    print("=" * 32)

    try:
        while True:
            print("\n[d] Download data")
            print("[v] Validate data")
            print("[h] Help")
            print("[q] Quit")
            choice = ask("> ").lower()

            if not choice:
                continue
            if choice == "d":
                download_flow()
            elif choice == "v":
                validation_flow()
            elif choice == "h":
                print(HELP_TEXT)
            elif choice in ("q", "quit", "exit"):
                print("Goodbye.")
                return 0
            else:
                print(f"  Unknown option: {choice!r}. Enter d, v, h, or q.")
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
