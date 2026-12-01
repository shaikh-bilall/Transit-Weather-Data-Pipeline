"""Add the daily snow on the ground to each hour of a season's hourly weather."""

import argparse
import sys
from pathlib import Path

import pandas as pd
from pandas.errors import MergeError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.filenames import hourly_weather_filename
from utils.months import MONTH_ABBR, season_months
from utils.paths import WEATHER_DAILY_DIRS, WEATHER_DIRS, WEATHER_HOURLY_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Weather Merger"
DAILY_INPUT_DIR = WEATHER_DAILY_DIRS["staging"]
HOURLY_INPUT_DIR = WEATHER_HOURLY_DIRS["staging"]
OUTPUT_DIR = WEATHER_DIRS["processed"]

JOIN_KEY = "Date"
SNOW_COLUMN = "Snow On Ground (cm)"
KEY_DTYPES = {JOIN_KEY: str}
MONTH_NUMBERS = {abbreviation: month for month, abbreviation in MONTH_ABBR.items()}


def parse_args(args=None):
    parser = argparse.ArgumentParser(description="Merge hourly weather data with daily snowfall data.")
    parser.add_argument(
        "--daily-filename", required=True, help="Input daily weather CSV filename in data/staging/weather/daily"
    )
    parser.add_argument(
        "--month", type=int, help="Process only this month (1-12); by default, process the whole season"
    )
    return parser.parse_args(args)


def parse_daily_filename(daily_filename):
    """Return (season, year) of a Daily-Weather-<Season>-<Year>.csv filename."""
    parts = daily_filename.replace(".csv", "").split("-")
    if len(parts) < 4 or parts[0] != "Daily" or parts[1] != "Weather":
        raise ValueError(
            f"Invalid daily filename format: {daily_filename!r}; expected "
            "Daily-Weather-<Season>-<Year>.csv."
        )
    return parts[2], parts[3]


def discover_hourly_files(year: str, months_of_season: list, month: int | None = None) -> list:
    """Return the staged hourly files of the season's months, or of one month of it."""
    if month is not None:
        if MONTH_ABBR.get(month) not in months_of_season:
            return []
        months_of_season = [MONTH_ABBR[month]]
    candidates = [
        HOURLY_INPUT_DIR / hourly_weather_filename(year, MONTH_NUMBERS[abbreviation])
        for abbreviation in months_of_season
    ]
    return [path for path in candidates if path.is_file()]


def read_csv(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, encoding="utf-8-sig", low_memory=False, dtype=KEY_DTYPES)
    frame.columns = frame.columns.str.strip()
    return frame


def check_columns(frame: pd.DataFrame, required: list, name: str) -> None:
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise ValueError(f"{name} file is missing columns: {missing}")


def build_output_path(hourly_path: Path) -> Path:
    return OUTPUT_DIR / f"{hourly_path.stem}-With-Snow.csv"


def filter_daily_by_months(daily: pd.DataFrame, months: list) -> pd.DataFrame:
    month_numbers = [f"{MONTH_NUMBERS[abbreviation]:02d}" for abbreviation in months]
    return daily[daily[JOIN_KEY].str[5:7].isin(month_numbers)]


def merge_snow(hourly: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    try:
        return hourly.merge(
            daily[[JOIN_KEY, SNOW_COLUMN]], on=JOIN_KEY, how="left", validate="many_to_one"
        )
    except MergeError as error:
        raise ValueError(f"Daily file has more than one row per {JOIN_KEY}; cannot merge safely.") from error


def process_hourly_file(hourly_path: Path, daily: pd.DataFrame) -> None:
    output_path = build_output_path(hourly_path)
    if output_path.resolve() == hourly_path.resolve():
        raise ValueError("Output path matches an input path; refusing to overwrite.")
    hourly = read_csv(hourly_path)
    check_columns(hourly, [JOIN_KEY], f"Hourly ({hourly_path.name})")
    merge_snow(hourly, daily).to_csv(output_path, index=False, encoding="utf-8-sig")
    report_success(OPERATION, f"{output_path.name} was merged successfully.")


def clean_and_merge(hourly_paths: list, daily_path: Path, months: list) -> None:
    daily = read_csv(daily_path)
    check_columns(daily, [JOIN_KEY, SNOW_COLUMN], "Daily")
    daily = filter_daily_by_months(daily, months)
    for hourly_path in hourly_paths:
        process_hourly_file(hourly_path, daily)


def merge_season(daily_filename, month=None):
    if month is not None and not 1 <= month <= 12:
        raise ValueError(f"Month must be between 1 and 12, got {month}.")
    season, year = parse_daily_filename(daily_filename)
    months_of_season = season_months(season)
    if not months_of_season:
        raise ValueError(f"No months found for season: {season!r}.")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    hourly_paths = discover_hourly_files(year, months_of_season, month)
    if not hourly_paths:
        raise FileNotFoundError(
            f"No matching hourly files found in {HOURLY_INPUT_DIR} for {season} {year}."
        )
    matched_months = [path.stem.split("-")[2] for path in hourly_paths]
    clean_and_merge(hourly_paths, DAILY_INPUT_DIR / daily_filename, matched_months)


def main(args=None) -> None:
    config = parse_args(args)
    try:
        merge_season(config.daily_filename, config.month)
    except (OSError, ValueError, KeyError, IndexError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)


if __name__ == "__main__":
    main()
