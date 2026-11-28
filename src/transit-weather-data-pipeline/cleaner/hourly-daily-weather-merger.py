import argparse
import sys
from pathlib import Path

import pandas as pd
from pandas.errors import MergeError

# Ensure the parent package is importable when running the script directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import (
    MONTH_ABBR,
    MONTH_TO_SEASON,
    WEATHER_DIRS,
    WEATHER_DAILY_DIRS,
    WEATHER_HOURLY_DIRS,
)


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Merge hourly weather data with daily snowfall data."
    )
    parser.add_argument(
        "--daily-filename",
        required=True,
        help="Input daily weather CSV filename in data/staging/weather/daily",
    )
    parser.add_argument(
        "--month",
        type=int,
        help="Process only this month (1-12); by default, process the whole season",
    )
    return parser.parse_args(args)


DAILY_INPUT_DIR = WEATHER_DAILY_DIRS["staging"]
HOURLY_INPUT_DIR = WEATHER_HOURLY_DIRS["staging"]
OUTPUT_DIR = WEATHER_DIRS["processed"]

# Discover matching hourly files in the hourly staging directory
def discover_hourly_files(year: str, season_months: list, month: int | None = None) -> list:
    """Scan hourly staging dir for files matching the year and season months."""
    if month is not None:
        month_abbr = MONTH_ABBR.get(month)
        if month_abbr not in season_months:
            return []
        candidate = HOURLY_INPUT_DIR / f"Hourly-Weather-{month_abbr}-{year}.csv"
        return [candidate] if candidate.is_file() else []

    matched = []
    for month_abbr in season_months:
        expected = f"Hourly-Weather-{month_abbr}-{year}.csv"
        candidate = HOURLY_INPUT_DIR / expected
        if candidate.exists():
            matched.append(candidate)
    return matched

JOIN_KEY = "Date"
SNOW_COLUMN = "Snow On Ground (cm)"
WEATHER_MERGER_KEY_DTYPES = {"Date": str}


def read_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(
        path,
        encoding="utf-8-sig",
        low_memory=False,
        dtype=WEATHER_MERGER_KEY_DTYPES,
    )
    df.columns = df.columns.str.strip()
    return df


def check_columns(df: pd.DataFrame, required: list, name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        print(f"{'─' * 50}")
        print(f"Weather Merger")
        print(f"{'─' * 50}")
        print(f"  Error:   {name} file is missing columns: {missing}")
        print(f"{'─' * 50}")
        sys.exit(1)


def build_output_path(hourly_path: Path) -> Path:
    return OUTPUT_DIR / f"{hourly_path.stem}-With-Snow.csv"


def filter_daily_by_months(daily: pd.DataFrame, months: list) -> pd.DataFrame:
    """Filter daily data to only include dates belonging to the matched months."""
    # Build a set of month strings (e.g., "09", "10") from month abbreviations
    month_nums = []
    for abbr in months:
        for num, a in MONTH_ABBR.items():
            if a == abbr:
                month_nums.append(num)
                break
    month_strs = [f"{m:02d}" for m in month_nums]
    
    # Filter by month in the Date column (format: "YYYY-MM-DD")
    mask = daily[JOIN_KEY].str[5:7].isin(month_strs)
    return daily[mask]


def merge_snow(hourly: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    daily_slim = daily[[JOIN_KEY, SNOW_COLUMN]]
    try:
        return hourly.merge(daily_slim, on=JOIN_KEY, how="left", validate="many_to_one")
    except MergeError:
        print(f"{'─' * 50}")
        print(f"Weather Merger")
        print(f"{'─' * 50}")
        print(f"  Error:   Daily file has more than one row per {JOIN_KEY}; cannot merge safely.")
        print(f"{'─' * 50}")
        sys.exit(1)


def process_hourly_file(hourly_path: Path, daily: pd.DataFrame, season: str) -> None:
    output_path = build_output_path(hourly_path)
    if output_path.resolve() == hourly_path.resolve():
        print(f"{'─' * 50}")
        print(f"Weather Merger")
        print(f"{'─' * 50}")
        print(f"  Error:   Output path matches an input path; refusing to overwrite.")
        print(f"{'─' * 50}")
        sys.exit(1)

    hourly = read_csv(hourly_path)
    check_columns(hourly, [JOIN_KEY], f"Hourly ({hourly_path.name})")

    merged = merge_snow(hourly, daily)
    merged.to_csv(output_path, index=False, encoding="utf-8-sig")

    unmatched = merged[SNOW_COLUMN].isna().sum()

    print(f"{'─' * 50}")
    print(f"Weather Merger")
    print(f"{'─' * 50}")
    print(f"  Season:  {season}")
    print(f"  Input:   {hourly_path.name}")
    print(f"  Output:  {output_path.name}")
    print(f"  Rows:    {len(merged)}")
    print(f"  Missing snow: {unmatched}")
    print(f"  Status:  Completed")


def clean_and_merge(
    hourly_paths: list, daily_path: Path, months: list, season: str
) -> None:
    daily = read_csv(daily_path)
    check_columns(daily, [JOIN_KEY, SNOW_COLUMN], "Daily")

    # Filter daily data to only include matched months
    daily_filtered = filter_daily_by_months(daily, months)

    for hourly_path in hourly_paths:
        process_hourly_file(hourly_path, daily_filtered, season)


def main(args=None) -> None:
    config = parse_args(args)
    daily_filename = config.daily_filename
    if config.month is not None and not 1 <= config.month <= 12:
        print(f"{'─' * 50}")
        print("Weather Merger")
        print(f"{'─' * 50}")
        print(f"  Error:   Month must be between 1 and 12, got {config.month}.")
        print(f"{'─' * 50}")
        sys.exit(1)

    # Parse year and season from the daily filename (e.g., Daily-Weather-Fall-2023.csv)
    filename_stem = daily_filename.replace(".csv", "")
    parts = filename_stem.split("-")
    if len(parts) < 4 or parts[0] != "Daily" or parts[1] != "Weather":
        print(f"{'─' * 50}")
        print(f"Weather Merger")
        print(f"{'─' * 50}")
        print(f"  Error:   Invalid daily filename format: {daily_filename!r}")
        print(f"  Expected: Daily-Weather-<Season>-<Year>.csv")
        print(f"{'─' * 50}")
        sys.exit(1)
    season = parts[2]
    year = parts[3]

    # Determine which months belong to the parsed season
    season_months = [abbr for abbr, value in MONTH_TO_SEASON.items() if value == season]
    if not season_months:
        print(f"{'─' * 50}")
        print(f"Weather Merger")
        print(f"{'─' * 50}")
        print(f"  Error:   No months found for season: {season!r}")
        print(f"{'─' * 50}")
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    hourly_paths = discover_hourly_files(year, season_months, config.month)
    if not hourly_paths:
        print(f"{'─' * 50}")
        print(f"Weather Merger")
        print(f"{'─' * 50}")
        print(f"  Error:   No matching hourly files found in {HOURLY_INPUT_DIR}")
        print(f"  Season:  {season!r}")
        print(f"  Year:    {year!r}")
        if config.month is not None:
            print(f"  Month:   {config.month!r}")
        else:
            print(f"  Expected months: {season_months}")
        print(f"{'─' * 50}")
        sys.exit(1)

    # Extract actual months covered by matched hourly files
    matched_months = []
    for path in hourly_paths:
        # Parse month abbreviation from filename: Hourly-Weather-{MonthAbbr}-{Year}.csv
        stem = path.stem  # e.g., "Hourly-Weather-Sep-2023"
        file_parts = stem.split("-")
        if len(file_parts) >= 3:
            matched_months.append(file_parts[2])

    daily_path = DAILY_INPUT_DIR / daily_filename
    clean_and_merge(hourly_paths, daily_path, matched_months, season)


if __name__ == "__main__":
    main()