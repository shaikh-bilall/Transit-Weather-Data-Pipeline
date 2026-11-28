import argparse
import sys
from pathlib import Path

import pandas as pd

# Ensure the parent package is importable when running the script directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import (
    MONTH_ABBR,
    MONTH_TO_SEASON,
    WEATHER_DAILY_DIRS,
    report_failure,
    report_success,
)


DAILY_WEATHER_COLUMN_MAP = {
    "Longitude (x)": "Station Longitude",
    "Latitude (y)": "Station Latitude",
    "Station Name": "Station Name",
    "Climate ID": "Station Climate ID",
    "Snow on Grnd (cm)": "Snow On Ground (cm)",
}


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Clean daily Environment Canada weather data."
    )
    parser.add_argument(
        "--input-filename",
        required=True,
        help="Input daily weather CSV filename in data/raw/weather/daily",
    )
    return parser.parse_args(args)


INPUT_DIR = WEATHER_DAILY_DIRS["raw"]
OUTPUT_DIR = WEATHER_DAILY_DIRS["staging"]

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


def clean_csv(input_path: Path, output_path: Path, season: str) -> None:
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Output path is the same as the input path.")

    df = pd.read_csv(input_path, encoding="utf-8-sig", low_memory=False)
    df.columns = df.columns.str.strip()

    required = list(DAILY_WEATHER_COLUMN_MAP) + DATE_PARTS
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing expected columns: {missing}")

    months = pd.to_numeric(df[MONTH_COLUMN], errors="coerce")
    df["_Season"] = months.map(lambda m: MONTH_TO_SEASON.get(MONTH_ABBR.get(m)))
    df = df[df["_Season"] == season].copy()
    df = df.drop(columns=["_Season"])

    df["Date"] = pd.to_datetime(df[DATE_PARTS]).dt.strftime("%Y-%m-%d")

    df = df.rename(columns=DAILY_WEATHER_COLUMN_MAP)[OUTPUT_ORDER]
    df.to_csv(output_path, index=False, encoding="utf-8-sig")

def main(args=None) -> None:
    config = parse_args(args)
    input_filename = config.input_filename

    try:
        parts = input_filename.replace(".csv", "").split("_")
        if len(parts) < 6:
            raise ValueError(
                f"Invalid input filename format: {input_filename!r}; expected "
                "en_climate_daily_MB_<station-id>_<year>_P1D.csv."
            )
        year = parts[5]

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        input_path = INPUT_DIR / input_filename
        for season in sorted(set(MONTH_TO_SEASON.values())):
            output_path = OUTPUT_DIR / f"Daily-Weather-{season}-{year}.csv"
            clean_csv(input_path, output_path, season)
            report_success(
                "Daily Weather Cleaner",
                f"{output_path.name} was cleaned successfully.",
            )
    except (OSError, ValueError, KeyError) as error:
        report_failure("Daily Weather Cleaner", error)
        sys.exit(1)


if __name__ == "__main__":
    main()