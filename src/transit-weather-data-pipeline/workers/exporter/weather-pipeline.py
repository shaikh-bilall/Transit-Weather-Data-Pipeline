#!/usr/bin/env python3
"""Download, clean and merge an academic year's weather.

Hourly observations come one month at a time; snow on the ground only comes in
the daily data, one calendar year at a time, which is cleaned into Fall and
Winter files and merged into each month's hourly data. Every month and year is
downloaded at the same time before any cleaning starts. A month's result
includes the daily year its snow comes from.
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
from utils.files import file_step, matching_files
from utils.months import SEASONS, academic_year_months, month_label, season_of, season_year
from utils.paths import WEATHER_DAILY_DIRS, WEATHER_DIRS, WEATHER_HOURLY_DIRS
from utils.reporting import exit_code, report_outcome
from utils.scripts import (
    first_failure,
    month_arguments,
    run_script,
    run_scripts_concurrently,
    step_failure,
    year_arguments,
)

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


def missing_source_failure(step, directory, pattern):
    return f"{step}: no downloaded file matching {pattern} in {directory}"


class WeatherRun:
    """One academic year's run; each stage records its steps' failures (None when a step passed)."""

    def __init__(self, year):
        self.year = year
        self.months = academic_year_months(year)
        self.daily_years = (year, year + 1)
        self.daily_downloads = {}
        self.hourly_downloads = {}
        self.daily_cleans = {}

    def download(self):
        """Download both daily years and every hourly month at the same time."""
        runs = [(DAILY_DOWNLOADER, year_arguments(daily_year)) for daily_year in self.daily_years] + [
            (HOURLY_DOWNLOADER, month_arguments(year, month)) for year, month in self.months
        ]
        reasons = run_scripts_concurrently(runs)
        daily_count = len(self.daily_years)
        self.daily_downloads = {
            daily_year: step_failure("daily download", reason)
            for daily_year, reason in zip(self.daily_years, reasons[:daily_count])
        }
        self.hourly_downloads = {
            period: step_failure("hourly download", reason)
            for period, reason in zip(self.months, reasons[daily_count:])
        }

    def clean_daily(self):
        for daily_year in self.daily_years:
            failure = self.daily_downloads[daily_year] or self._clean_daily_year(daily_year)
            for season in SEASONS:
                self.daily_cleans[(daily_year, season)] = failure or file_step(
                    "daily clean", STAGING_DAILY_DIR / daily_weather_filename(season, daily_year)
                )

    def _clean_daily_year(self, daily_year):
        pattern = daily_weather_source_glob(daily_year)
        raw_file = find_source_file(RAW_DAILY_DIR, pattern)
        if raw_file is None:
            return missing_source_failure("daily clean", RAW_DAILY_DIR, pattern)
        return step_failure("daily clean", run_script(DAILY_CLEANER, ["--input-filename", raw_file.name]))

    def clean_hourly_and_merge(self):
        """Clean and merge each month, reporting it as soon as it is done; return whether each passed."""
        return [
            report_outcome(OPERATION, month_label(year, month), self._month_failure(year, month))
            for year, month in self.months
        ]

    def _month_failure(self, year, month):
        season = season_of(month)
        daily_year = season_year(self.year, season)
        hourly_failure = first_failure([
            lambda: self.hourly_downloads[(year, month)],
            lambda: self._clean_hourly_month(year, month),
            lambda: file_step("hourly clean", STAGING_HOURLY_DIR / hourly_weather_filename(year, month)),
        ])
        return first_failure([
            lambda: self.daily_downloads[daily_year],
            lambda: hourly_failure,
            lambda: self.daily_cleans[(daily_year, season)],
            lambda: self._merge_month(year, month, season, daily_year),
            lambda: file_step("merge", PROCESSED_DIR / merged_weather_filename(year, month)),
        ])

    def _clean_hourly_month(self, year, month):
        pattern = hourly_weather_source_glob(year, month)
        raw_file = find_source_file(RAW_HOURLY_DIR, pattern)
        if raw_file is None:
            return missing_source_failure("hourly clean", RAW_HOURLY_DIR, pattern)
        return step_failure("hourly clean", run_script(HOURLY_CLEANER, ["--input-filename", raw_file.name]))

    def _merge_month(self, year, month, season, daily_year):
        arguments = ["--daily-filename", daily_weather_filename(season, daily_year), "--month", str(month)]
        return step_failure("merge", run_script(WEATHER_MERGER, arguments))


def main(args=None):
    run = WeatherRun(parse_args(args).year)
    run.download()
    run.clean_daily()
    return exit_code(run.clean_hourly_and_merge())


if __name__ == "__main__":
    raise SystemExit(main())
