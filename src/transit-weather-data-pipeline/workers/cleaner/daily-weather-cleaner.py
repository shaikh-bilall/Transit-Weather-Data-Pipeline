"""Clean one calendar year of daily weather into a Fall file and a Winter file.

Only snow on the ground is kept from the daily data: the hourly data has the rest.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.filenames import daily_weather_filename
from utils.months import MONTH_ABBR, MONTH_TO_SEASON, SEASONS
from utils.paths import WEATHER_DAILY_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Daily Weather Cleaner"
INPUT_DIR = WEATHER_DAILY_DIRS["raw"]
OUTPUT_DIR = WEATHER_DAILY_DIRS["staging"]

DAILY_WEATHER_COLUMN_MAP = {
    "Longitude (x)": "Station Longitude",
    "Latitude (y)": "Station Latitude",
    "Station Name": "Station Name",
    "Climate ID": "Station Climate ID",
    "Snow on Grnd (cm)": "Snow On Ground (cm)",
}
MONTH_COLUMN = "Month"
DATE_PARTS = ["Year", "Month", "Day"]
OUTPUT_ORDER = [
    "Station Longitude",
    "Station Latitude",
    "Station Name",
    "Station Climate ID",
    "Date",
    "Snow On Ground (cm)",
]


def parse_args(args=None):
    parser = argparse.ArgumentParser(description="Clean daily Environment Canada weather data.")
    parser.add_argument(
        "--input-filename", required=True, help="Input daily weather CSV filename in data/raw/weather/daily"
    )
    return parser.parse_args(args)


def year_of_filename(input_filename):
    parts = input_filename.replace(".csv", "").split("_")
    if len(parts) < 6:
        raise ValueError(
            f"Invalid input filename format: {input_filename!r}; expected "
            "en_climate_daily_MB_<station-id>_<year>_P1D.csv."
        )
    return parts[5]


def read_daily(input_path):
    frame = pd.read_csv(input_path, encoding="utf-8-sig", low_memory=False)
    frame.columns = frame.columns.str.strip()
    missing = [c for c in list(DAILY_WEATHER_COLUMN_MAP) + DATE_PARTS if c not in frame.columns]
    if missing:
        raise ValueError(f"Missing expected columns: {missing}")
    return frame


def season_rows(frame, season):
    months = pd.to_numeric(frame[MONTH_COLUMN], errors="coerce")
    seasons = months.map(lambda month: MONTH_TO_SEASON.get(MONTH_ABBR.get(month)))
    return frame[seasons == season].copy()


def clean_csv(input_path: Path, output_path: Path, season: str) -> None:
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Output path is the same as the input path.")
    frame = season_rows(read_daily(input_path), season)
    frame["Date"] = pd.to_datetime(frame[DATE_PARTS]).dt.strftime("%Y-%m-%d")
    frame = frame.rename(columns=DAILY_WEATHER_COLUMN_MAP)[OUTPUT_ORDER]
    frame.to_csv(output_path, index=False, encoding="utf-8-sig")


def main(args=None) -> None:
    config = parse_args(args)
    try:
        year = year_of_filename(config.input_filename)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        input_path = INPUT_DIR / config.input_filename
        for season in SEASONS:
            output_path = OUTPUT_DIR / daily_weather_filename(season, year)
            clean_csv(input_path, output_path, season)
            report_success(OPERATION, f"{output_path.name} was cleaned successfully.")
    except (OSError, ValueError, KeyError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)


if __name__ == "__main__":
    main()
