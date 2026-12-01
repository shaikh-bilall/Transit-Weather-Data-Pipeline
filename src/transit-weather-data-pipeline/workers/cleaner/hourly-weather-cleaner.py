"""Clean one month of hourly weather, keeping the observations the database uses."""

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.filenames import hourly_weather_filename
from utils.months import MONTH_ABBR
from utils.paths import WEATHER_HOURLY_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Hourly Weather Cleaner"
INPUT_DIR = WEATHER_HOURLY_DIRS["raw"]
OUTPUT_DIR = WEATHER_HOURLY_DIRS["staging"]

# noinspection SpellCheckingInspection
HOURLY_WEATHER_COLUMN_MAP = {
    "Longitude (x)": "Station Longitude",
    "Latitude (y)": "Station Latitude",
    "Station Name": "Station Name",
    "Climate ID": "Station Climate ID",
    "Time (LST)": "Time (LST)",
    "Temp (°C)": "Temperature (Celsius)",
    "Precip. Amount (mm)": "Precipitation (mm)",
    "Wind Chill": "Wind Chill",
}
DATE_PARTS = ["Year", "Month", "Day"]
OUTPUT_ORDER = [
    "Station Longitude",
    "Station Latitude",
    "Station Name",
    "Station Climate ID",
    "Date",
    "Time (LST)",
    "Temperature (Celsius)",
    "Precipitation (mm)",
    "Wind Chill",
]


def parse_args(args=None):
    parser = argparse.ArgumentParser(description="Clean hourly Environment Canada weather data.")
    parser.add_argument(
        "--input-filename", required=True, help="Input hourly weather CSV filename in data/raw/weather/hourly"
    )
    return parser.parse_args(args)


def month_of_filename(input_filename):
    """Return (year, month) of an en_climate_hourly_MB_<station-id>_mm-yyyy_P1H.csv filename."""
    parts = input_filename.replace(".csv", "").split("_")
    if len(parts) < 6:
        raise ValueError(
            f"Invalid input filename format: {input_filename!r}; expected "
            "en_climate_hourly_MB_<station-id>_mm-yyyy_P1H.csv."
        )
    month_year = parts[5].split("-")
    if len(month_year) != 2:
        raise ValueError(
            f"Invalid month-year segment: {parts[5]!r} in filename "
            f"{input_filename!r}; expected mm-yyyy."
        )
    month = int(month_year[0])
    if month not in MONTH_ABBR:
        raise ValueError(f"Invalid month number: {month}. Expected 1-12.")
    return month_year[1], month


def clean_csv(input_path: Path, output_path: Path) -> None:
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Output path is the same as the input path.")
    frame = pd.read_csv(input_path, encoding="utf-8-sig", low_memory=False)
    frame.columns = frame.columns.str.strip()
    missing = [c for c in list(HOURLY_WEATHER_COLUMN_MAP) + DATE_PARTS if c not in frame.columns]
    if missing:
        raise ValueError(f"Missing expected columns: {missing}")
    frame["Date"] = pd.to_datetime(frame[DATE_PARTS]).dt.strftime("%Y-%m-%d")
    frame = frame.rename(columns=HOURLY_WEATHER_COLUMN_MAP)[OUTPUT_ORDER]
    frame.to_csv(output_path, index=False, encoding="utf-8-sig")


def main(args=None) -> None:
    config = parse_args(args)
    try:
        year, month = month_of_filename(config.input_filename)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / hourly_weather_filename(year, month)
        clean_csv(INPUT_DIR / config.input_filename, output_path)
    except (OSError, ValueError, KeyError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, f"{output_path.name} was cleaned successfully.")


if __name__ == "__main__":
    main()
