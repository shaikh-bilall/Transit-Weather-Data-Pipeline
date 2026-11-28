#!/usr/bin/env python3
"""Download, clean, and merge weather data for an academic year."""

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = PIPELINE_DIR.parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
DOWNLOADER_DIR = PACKAGE_DIR / "downloader"
CLEANER_DIR = PACKAGE_DIR / "cleaner"
DAILY_DOWNLOADER = DOWNLOADER_DIR / "daily-weather-download.py"
HOURLY_DOWNLOADER = DOWNLOADER_DIR / "hourly-weather-download.py"
DAILY_CLEANER = CLEANER_DIR / "daily-weather-cleaner.py"
HOURLY_CLEANER = CLEANER_DIR / "hourly-weather-cleaner.py"
WEATHER_MERGER = CLEANER_DIR / "hourly-daily-weather-merger.py"
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    MONTH_ABBR,
    MONTH_TO_SEASON,
    WEATHER_DAILY_DIRS,
    WEATHER_DIRS,
    WEATHER_HOURLY_DIRS,
    require_file,
)  # noqa: E402

RAW_DAILY_DIR = WEATHER_DAILY_DIRS["raw"]
RAW_HOURLY_DIR = WEATHER_HOURLY_DIRS["raw"]
STAGING_DAILY_DIR = WEATHER_DAILY_DIRS["staging"]
STAGING_HOURLY_DIR = WEATHER_HOURLY_DIRS["staging"]
PROCESSED_DIR = WEATHER_DIRS["processed"]


def parse_args(args=None):
    """Parse the starting year of the academic year."""
    parser = argparse.ArgumentParser(
        description="Download and process weather data for an academic year (Sep-Apr)."
    )
    parser.add_argument(
        "year",
        type=int,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    parsed = parser.parse_args(args)
    latest_start_year = date.today().year - 1
    if not 1840 <= parsed.year <= latest_start_year:
        parser.error(
            f"Starting year must be between 1840 and {latest_start_year}, "
            f"got {parsed.year}."
        )
    return parsed


def get_academic_year_months(year):
    """Return (year, month) pairs from September through the following April."""
    return [(year, month) for month in range(9, 13)] + [
        (year + 1, month) for month in range(1, 5)
    ]


def find_source_file(directory, pattern):
    """Return the first source file matching a downloader's naming pattern."""
    directory = Path(directory)
    if not directory.is_dir():
        print(f"  Failed: source directory not found: {directory}")
        return None
    matches = sorted(path for path in directory.glob(pattern) if path.is_file())
    return matches[0] if matches else None


def run_script(script, arguments, label):
    """Run one downloader, cleaner, or merger and return its exit code."""
    command = [sys.executable, str(script), *arguments]
    print(f"  {label}")
    try:
        result = subprocess.run(command, cwd=PROJECT_ROOT)
    except OSError as error:
        print(f"  Failed: {label} ({error})")
        return 1
    if result.returncode != 0:
        print(f"  Failed: {label} (exit code {result.returncode})")
    return result.returncode


def main(args=None):
    """Run weather downloads and processing for September through April."""
    config = parse_args(args)
    year = config.year
    months = get_academic_year_months(year)
    failures = []

    print(f"Weather pipeline: academic year {year}-{year + 1}")

    daily_downloaded = {}
    for daily_year in (year, year + 1):
        label = f"Daily download ({daily_year})"
        daily_downloaded[daily_year] = (
            run_script(DAILY_DOWNLOADER, ["--year", str(daily_year)], label) == 0
        )
        if not daily_downloaded[daily_year]:
            failures.append(label)

    hourly_downloaded = {}
    for month_year, month in months:
        label = f"Hourly download ({month:02d}-{month_year})"
        hourly_downloaded[(month_year, month)] = (
            run_script(
                HOURLY_DOWNLOADER,
                ["--year", str(month_year), "--month", str(month)],
                label,
            )
            == 0
        )
        if not hourly_downloaded[(month_year, month)]:
            failures.append(label)

    daily_cleaned = {}
    for daily_year in (year, year + 1):
        if not daily_downloaded[daily_year]:
            continue
        pattern = f"en_climate_daily_*_{daily_year}_P1D.csv"
        raw_file = find_source_file(RAW_DAILY_DIR, pattern)
        if raw_file is None:
            failures.append(f"Daily source file missing ({daily_year})")
            print(f"  Failed: no daily source file found for {daily_year}.")
            continue
        label = f"Daily clean ({daily_year})"
        if run_script(DAILY_CLEANER, ["--input-filename", raw_file.name], label) != 0:
            failures.append(label)
            continue

        for season in sorted(set(MONTH_TO_SEASON.values())):
            output_path = STAGING_DAILY_DIR / f"Daily-Weather-{season}-{daily_year}.csv"
            daily_cleaned[(daily_year, season)] = require_file(
                output_path, "Daily cleaner output"
            )
            if not daily_cleaned[(daily_year, season)]:
                failures.append(f"Daily clean output missing ({season}-{daily_year})")

    hourly_cleaned = {}
    for month_year, month in months:
        period = (month_year, month)
        pattern = f"en_climate_hourly_*_{month:02d}-{month_year}_P1H.csv"
        if hourly_downloaded[period]:
            raw_file = find_source_file(RAW_HOURLY_DIR, pattern)
            if raw_file is None:
                failures.append(f"Hourly source file missing ({month:02d}-{month_year})")
                print(
                    f"  Failed: no hourly source file found for "
                    f"{month:02d}-{month_year}."
                )
            else:
                abbreviation = MONTH_ABBR[month]
                output_path = (
                    STAGING_HOURLY_DIR
                    / f"Hourly-Weather-{abbreviation}-{month_year}.csv"
                )
                label = f"Hourly clean ({month:02d}-{month_year})"
                if (
                    run_script(
                        HOURLY_CLEANER,
                        ["--input-filename", raw_file.name],
                        label,
                    )
                    != 0
                ):
                    failures.append(label)
                else:
                    hourly_cleaned[period] = require_file(
                        output_path, "Hourly cleaner output"
                    )
                    if not hourly_cleaned[period]:
                        failures.append(f"{label} output missing")

        season = "Fall" if month >= 9 else "Winter"
        daily_year = year if season == "Fall" else year + 1
        if not hourly_cleaned.get(period, False):
            continue
        if not daily_cleaned.get((daily_year, season), False):
            continue

        abbreviation = MONTH_ABBR[month]
        label = f"Weather merge ({month:02d}-{month_year})"
        if run_script(
            WEATHER_MERGER,
            [
                "--daily-filename",
                f"Daily-Weather-{season}-{daily_year}.csv",
                "--month",
                str(month),
            ],
            label,
        ) != 0:
            failures.append(label)
            continue

        output_path = PROCESSED_DIR / f"Hourly-Weather-{abbreviation}-{month_year}-With-Snow.csv"
        if not require_file(output_path, "Weather merger output"):
            failures.append(f"{label} output missing")

    if failures:
        print(f"\nWeather pipeline failed for {len(failures)} step(s):")
        for failure in failures:
            print(f"  {failure}")
        return 1

    print(f"\nWeather pipeline completed all {len(months)} months.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())