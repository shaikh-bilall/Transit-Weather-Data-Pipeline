#!/usr/bin/env python3
"""Interactive command-line entry point for the transit/weather data pipeline.

Run from anywhere with:

    python src/main.py

The CLI orchestrates the existing downloader and cleaner scripts. It does not
modify them; it only decides which scripts to run and reports the resulting
files.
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

DATA_DIR = PROJECT_ROOT / "data"
RAW_WEATHER_DAILY = DATA_DIR / "raw" / "weather" / "daily"
RAW_WEATHER_HOURLY = DATA_DIR / "raw" / "weather" / "hourly"
RAW_TRANSIT = DATA_DIR / "raw" / "transit"
STAGING_WEATHER_DAILY = DATA_DIR / "staging" / "weather" / "daily"
STAGING_WEATHER_HOURLY = DATA_DIR / "staging" / "weather" / "hourly"
STAGING_TRANSIT = DATA_DIR / "staging" / "transit"
PROCESSED_WEATHER = DATA_DIR / "processed" / "weather"
PROCESSED_TRANSIT = DATA_DIR / "processed" / "transit"

sys.path.insert(0, str(PACKAGE_DIR))

from utils import MONTH_ABBR, MONTH_FULL, MONTH_NAMES, MONTH_TO_SEASON  # noqa: E402

# The daily weather cleaner and merger only map Fall (Sep-Dec) and Winter
# (Jan-Apr), so the merged weather output is only available for these months.
WEATHER_MONTHS = {
    number
    for number, abbreviation in MONTH_ABBR.items()
    if abbreviation in MONTH_TO_SEASON
}

MONTH_ALIASES = dict(MONTH_NAMES)
MONTH_ALIASES["sept"] = 9

HELP_TEXT = """
What you can download
---------------------
Weather (Environment Canada, Winnipeg station 27174)
  Hourly observations plus daily snow-on-ground data, cleaned and merged.
  Final file: data/processed/weather/Hourly-Weather-<Mon>-<Year>-With-Snow.csv
  Weather output is produced for September-April only.

Transit (Winnipeg Open Data)
  Monthly on-time performance data, downloaded and cleaned.
  Final file: data/processed/transit/Transit-<Month>-<Year>.csv

What the download option asks
-----------------------------
1. Dataset: [w]eather, [t]ransit, or [b]oth
2. Period:  [m]onth or [a]cademic year (September-April)
3. Year, plus month if you chose a single month.
   For an academic year, enter the starting year:
   2023 means September 2023 through April 2024.

Where files go
--------------
  data/raw/...       original downloads
  data/staging/...   cleaned intermediate files
  data/processed/... final cleaned files

Existing outputs are skipped, so rerunning is safe. The summary always
shows the final file locations, even when nothing new was downloaded.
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


def display_path(path: Path) -> str:
    """Return a project-relative path when possible."""
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def snapshot_files() -> dict[Path, tuple[int, int]]:
    """Record size and modification time for every file under data/."""
    if not DATA_DIR.exists():
        return {}
    return {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in DATA_DIR.rglob("*")
        if path.is_file()
    }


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


def is_up_to_date(output: Path, inputs: list[Path]) -> bool:
    """Return True when output exists and is at least as new as its inputs."""
    if not output.exists():
        return False
    if not inputs or not all(path.exists() for path in inputs):
        return False
    output_mtime = output.stat().st_mtime_ns
    return all(output_mtime >= path.stat().st_mtime_ns for path in inputs)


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


def print_skip(label: str) -> None:
    print(f"\n> {label} skipped: output is already up to date")


def print_complete(label: str) -> None:
    print(f"\n> {label}: all outputs are already up to date; skipping.")


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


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


def weather_entry_is_up_to_date(entry: WeatherMonthEntry) -> bool:
    """Check a weather output against staging and any raw files that exist."""
    inputs = [entry.hourly_staging, entry.daily_season]
    hourly_raw = find_one(
        RAW_WEATHER_HOURLY, f"*_{entry.month:02d}-{entry.year}_P1H.csv"
    )
    daily_raw = find_one(
        RAW_WEATHER_DAILY, f"*_{entry.daily_year}_P1D.csv"
    )
    if hourly_raw is not None:
        inputs.append(hourly_raw)
    if daily_raw is not None:
        inputs.append(daily_raw)
    return is_up_to_date(entry.final, inputs)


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

    daily_raw = find_one(RAW_WEATHER_DAILY, f"*_{year}_P1D.csv")
    hourly_raw = find_one(
        RAW_WEATHER_HOURLY, f"*_{month:02d}-{year}_P1H.csv"
    )

    inputs = [hourly_staging, daily_season]
    if daily_raw is not None:
        inputs.append(daily_raw)
    if hourly_raw is not None:
        inputs.append(hourly_raw)

    if is_up_to_date(final_path, inputs):
        add_supporting(
            report,
            daily_raw,
            hourly_raw,
            daily_fall,
            daily_winter,
            hourly_staging,
        )
        print_complete(f"Weather data for {MONTH_FULL[month]} {year}")
        return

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

    daily_outputs = [daily_fall, daily_winter]
    if daily_raw is None:
        report.add_failure(f"Daily weather file is missing for {year}.")
    elif all(is_up_to_date(path, [daily_raw]) for path in daily_outputs):
        print_skip(f"Daily weather cleaner ({year})")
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
    elif is_up_to_date(hourly_staging, [hourly_raw]):
        print_skip(f"Hourly weather cleaner ({abbreviation}-{year})")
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
    elif is_up_to_date(final_path, [hourly_staging, daily_season]):
        print_skip(f"Weather merger ({abbreviation}-{year})")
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

    if is_up_to_date(final_path, [staging_csv]):
        add_supporting(report, raw_zip, staging_csv)
        print_complete(f"Transit data for {month_name} {year}")
        return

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
    elif is_up_to_date(final_path, [staging_csv]):
        print_skip(f"Transit cleaner ({month_name}-{year})")
    elif not run_script(
        CLEANER_DIR / "transit-cleaner.py",
        ["--input-filename", staging_csv.name],
        f"Transit cleaner ({month_name}-{year})",
    ):
        report.add_failure(
            f"Transit cleaner failed for {month_name}-{year}."
        )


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

    complete = all(weather_entry_is_up_to_date(entry) for entry in entries)

    if complete:
        print_complete(f"Weather data for academic year {start_year}")
        return

    if not run_script(
        DOWNLOADER_DIR / "academic-year-weather-download.py",
        ["--year", str(start_year)],
        f"Academic-year weather download ({start_year})",
    ):
        report.add_failure(
            f"Academic-year weather download failed for {start_year}."
        )

    # The daily cleaner writes both seasons for a calendar year; only the
    # season that belongs to the academic year is merged below.
    for daily_year in (start_year, start_year + 1):
        raw_daily = find_one(RAW_WEATHER_DAILY, f"*_{daily_year}_P1D.csv")
        daily_outputs = [
            STAGING_WEATHER_DAILY
            / f"Daily-Weather-Fall-{daily_year}.csv",
            STAGING_WEATHER_DAILY
            / f"Daily-Weather-Winter-{daily_year}.csv",
        ]
        if raw_daily is None:
            report.add_failure(
                f"Daily weather file is missing for {daily_year}."
            )
        elif all(is_up_to_date(path, [raw_daily]) for path in daily_outputs):
            print_skip(f"Daily weather cleaner ({daily_year})")
        elif not run_script(
            CLEANER_DIR / "daily-weather-cleaner.py",
            ["--input-filename", raw_daily.name],
            f"Daily weather cleaner ({daily_year})",
        ):
            report.add_failure(
                f"Daily weather cleaner failed for {daily_year}."
            )

    for entry in entries:
        raw_hourly = find_one(
            RAW_WEATHER_HOURLY,
            f"*_{entry.month:02d}-{entry.year}_P1H.csv",
        )
        label = f"{entry.abbreviation}-{entry.year}"

        if raw_hourly is None:
            report.add_failure(
                f"Hourly weather file is missing for {label}."
            )
        elif is_up_to_date(entry.hourly_staging, [raw_hourly]):
            print_skip(f"Hourly weather cleaner ({label})")
        elif not run_script(
            CLEANER_DIR / "hourly-weather-cleaner.py",
            ["--input-filename", raw_hourly.name],
            f"Hourly weather cleaner ({label})",
        ):
            report.add_failure(
                f"Hourly weather cleaner failed for {label}."
            )

    groups = [
        ("Fall", start_year, entries[:4]),
        ("Winter", start_year + 1, entries[4:]),
    ]
    for season, daily_year, group in groups:
        daily_season = (
            STAGING_WEATHER_DAILY
            / f"Daily-Weather-{season}-{daily_year}.csv"
        )
        label = f"{season}-{daily_year}"

        if not daily_season.exists():
            report.add_failure(
                f"Cannot merge weather data: {daily_season.name} is missing."
            )
            continue

        if all(
            is_up_to_date(entry.final, [entry.hourly_staging, daily_season])
            for entry in group
        ):
            print_skip(f"Weather merger ({label})")
            continue

        if not run_script(
            CLEANER_DIR / "hourly-daily-weather-merger.py",
            ["--daily-filename", daily_season.name],
            f"Weather merger ({label})",
        ):
            report.add_failure(f"Weather merger failed for {label}.")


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

    if all(is_up_to_date(entry.final, [entry.staging]) for entry in entries):
        print_complete(f"Transit data for academic year {start_year}")
        return

    if not run_script(
        DOWNLOADER_DIR / "academic-year-transit-download.py",
        ["--year", str(start_year)],
        f"Academic-year transit download ({start_year})",
    ):
        report.add_failure(
            f"Academic-year transit download failed for {start_year}."
        )

    for entry in entries:
        label = f"{MONTH_FULL[entry.month]} {entry.year}"

        if not entry.staging.exists():
            report.add_failure(
                f"Transit staging CSV is missing for {label}."
            )
        elif is_up_to_date(entry.final, [entry.staging]):
            print_skip(f"Transit cleaner ({label})")
        elif not run_script(
            CLEANER_DIR / "transit-cleaner.py",
            ["--input-filename", entry.staging.name],
            f"Transit cleaner ({label})",
        ):
            report.add_failure(f"Transit cleaner failed for {label}.")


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


def download_flow() -> None:
    """Ask what to download, run the pipeline, and print a summary."""
    dataset = ask_choice(
        "Dataset [w]eather, [t]ransit, [b]oth: ",
        {"w": "weather", "t": "transit", "b": "both"},
    )
    period = ask_choice(
        "Period [m]onth, [a]cademic year: ",
        {"m": "month", "a": "academic"},
    )

    if period == "month":
        year, month, dataset = ask_monthly_period(dataset)
        before = snapshot_files()
        reports: list[RunReport] = []

        if dataset in ("weather", "both"):
            report = RunReport(
                title=f"Weather data for {MONTH_FULL[month]} {year}"
            )
            run_weather_month(year, month, report)
            reports.append(report)

        if dataset in ("transit", "both"):
            report = RunReport(
                title=f"Transit data for {MONTH_FULL[month]} {year}"
            )
            run_transit_month(year, month, report)
            reports.append(report)

        print_summary(reports, before)
        return

    start_year = ask_year(
        "Starting year (e.g. 2023 for Sep 2023 - Apr 2024): ",
        1840,
        date.today().year - 1,
    )
    before = snapshot_files()
    reports = []

    if dataset in ("weather", "both"):
        report = RunReport(
            title=(
                f"Weather data for academic year {start_year} "
                f"(Sep {start_year} - Apr {start_year + 1})"
            )
        )
        run_weather_academic(start_year, report)
        reports.append(report)

    if dataset in ("transit", "both"):
        report = RunReport(
            title=(
                f"Transit data for academic year {start_year} "
                f"(Sep {start_year} - Apr {start_year + 1})"
            )
        )
        run_transit_academic(start_year, report)
        reports.append(report)

    print_summary(reports, before)


def main() -> int:
    """Run the interactive menu until the user quits."""
    print("Transit & Weather Data Pipeline")
    print("=" * 32)

    try:
        while True:
            print("\n[d] Download data")
            print("[h] Help")
            print("[q] Quit")
            choice = ask("> ").lower()

            if not choice:
                continue
            if choice == "d":
                download_flow()
            elif choice == "h":
                print(HELP_TEXT)
            elif choice in ("q", "quit", "exit"):
                print("Goodbye.")
                return 0
            else:
                print(f"  Unknown option: {choice!r}. Enter d, h, or q.")
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
