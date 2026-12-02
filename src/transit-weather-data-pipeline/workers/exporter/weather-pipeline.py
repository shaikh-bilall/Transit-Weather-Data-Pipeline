#!/usr/bin/env python3
"""Download, clean and merge an academic year's weather.

Hourly observations come one month at a time; snow on the ground only comes in
the daily data, one calendar year at a time, which is cleaned into Fall and
Winter files and merged into each month's hourly data. Every month and year is
downloaded at the same time before any cleaning starts.
"""

import sys
from datetime import date
from pathlib import Path

WORKERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKERS_DIR.parent / "packages"))

from utils.cli import academic_year_parser, check_recorded_year
from utils.filenames import (
    daily_weather_filename,
    daily_weather_source_glob,
    hourly_weather_filename,
    hourly_weather_source_glob,
    merged_weather_filename,
)
from utils.files import matching_files, require_file
from utils.months import SEASONS, academic_year_months, season_of, season_year
from utils.paths import WEATHER_DAILY_DIRS, WEATHER_DIRS, WEATHER_HOURLY_DIRS
from utils.reporting import report_steps
from utils.scripts import month_arguments, run_script, run_scripts_concurrently, year_arguments

OPERATION = "Weather Pipeline"
DOWNLOADER_DIR = WORKERS_DIR / "downloader"
CLEANER_DIR = WORKERS_DIR / "cleaner"
DAILY_DOWNLOADER = DOWNLOADER_DIR / "daily-weather-download.py"
HOURLY_DOWNLOADER = DOWNLOADER_DIR / "hourly-weather-download.py"
DAILY_CLEANER = CLEANER_DIR / "daily-weather-cleaner.py"
HOURLY_CLEANER = CLEANER_DIR / "hourly-weather-cleaner.py"
WEATHER_MERGER = WORKERS_DIR / "merger" / "hourly-daily-weather-merger.py"

RAW_DAILY_DIR = WEATHER_DAILY_DIRS["raw"]
RAW_HOURLY_DIR = WEATHER_HOURLY_DIRS["raw"]
STAGING_DAILY_DIR = WEATHER_DAILY_DIRS["staging"]
STAGING_HOURLY_DIR = WEATHER_HOURLY_DIRS["staging"]
PROCESSED_DIR = WEATHER_DIRS["processed"]


def parse_args(args=None):
    parser = academic_year_parser("Download and process weather data for an academic year (Sep-Apr).")
    parsed = parser.parse_args(args)
    check_recorded_year(parser, parsed.year, latest=date.today().year - 1, label="Starting year")
    return parsed


def find_source_file(directory, pattern):
    matches = matching_files(directory, pattern)
    return matches[0] if matches else None


class WeatherRun:
    """One academic year's run; each stage records its failures and what later stages can use."""

    def __init__(self, year):
        self.year = year
        self.months = academic_year_months(year)
        self.daily_years = (year, year + 1)
        self.failures = []
        self.daily_downloaded = {}
        self.hourly_downloaded = {}
        self.daily_cleaned = {}

    def _run(self, script, arguments, label):
        succeeded = run_script(script, arguments) == 0
        if not succeeded:
            self.failures.append(label)
        return succeeded

    def download(self):
        """Download both daily years and every hourly month at the same time."""
        downloads = [
            (DAILY_DOWNLOADER, year_arguments(daily_year), f"Daily download ({daily_year})")
            for daily_year in self.daily_years
        ] + [
            (HOURLY_DOWNLOADER, month_arguments(year, month), f"Hourly download ({month:02d}-{year})")
            for year, month in self.months
        ]
        exit_codes = run_scripts_concurrently((script, arguments) for script, arguments, _ in downloads)
        succeeded = []
        for (_script, _arguments, label), code in zip(downloads, exit_codes):
            succeeded.append(code == 0)
            if code != 0:
                self.failures.append(label)
        daily_count = len(self.daily_years)
        self.daily_downloaded = dict(zip(self.daily_years, succeeded[:daily_count]))
        self.hourly_downloaded = dict(zip(self.months, succeeded[daily_count:]))

    def clean_daily(self):
        for daily_year in self.daily_years:
            if self.daily_downloaded[daily_year]:
                self._clean_daily_year(daily_year)

    def _clean_daily_year(self, daily_year):
        raw_file = find_source_file(RAW_DAILY_DIR, daily_weather_source_glob(daily_year))
        if raw_file is None:
            self.failures.append(f"Daily source file missing ({daily_year})")
            return
        if not self._run(DAILY_CLEANER, ["--input-filename", raw_file.name], f"Daily clean ({daily_year})"):
            return
        for season in SEASONS:
            cleaned = require_file(STAGING_DAILY_DIR / daily_weather_filename(season, daily_year))
            self.daily_cleaned[(daily_year, season)] = cleaned
            if not cleaned:
                self.failures.append(f"Daily clean output missing ({season}-{daily_year})")

    def clean_hourly_and_merge(self):
        for year, month in self.months:
            if self.hourly_downloaded[(year, month)] and self._clean_hourly_month(year, month):
                self._merge_month(year, month)

    def _clean_hourly_month(self, year, month):
        raw_file = find_source_file(RAW_HOURLY_DIR, hourly_weather_source_glob(year, month))
        if raw_file is None:
            self.failures.append(f"Hourly source file missing ({month:02d}-{year})")
            return False
        label = f"Hourly clean ({month:02d}-{year})"
        if not self._run(HOURLY_CLEANER, ["--input-filename", raw_file.name], label):
            return False
        if not require_file(STAGING_HOURLY_DIR / hourly_weather_filename(year, month)):
            self.failures.append(f"{label} output missing")
            return False
        return True

    def _merge_month(self, year, month):
        season = season_of(month)
        daily_year = season_year(self.year, season)
        if not self.daily_cleaned.get((daily_year, season), False):
            return
        label = f"Weather merge ({month:02d}-{year})"
        arguments = ["--daily-filename", daily_weather_filename(season, daily_year), "--month", str(month)]
        if not self._run(WEATHER_MERGER, arguments, label):
            return
        if not require_file(PROCESSED_DIR / merged_weather_filename(year, month)):
            self.failures.append(f"{label} output missing")


def main(args=None):
    year = parse_args(args).year
    run = WeatherRun(year)
    run.download()
    run.clean_daily()
    run.clean_hourly_and_merge()
    return report_steps(
        OPERATION, run.failures, f"academic year {year}-{year + 1} was processed successfully."
    )


if __name__ == "__main__":
    raise SystemExit(main())
