import argparse
import sys
from pathlib import Path

import pandas as pd

# Ensure the parent package is importable when running the script directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import MONTH_ABBR, WEATHER_HOURLY_DIRS, report_failure, report_success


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


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Clean hourly Environment Canada weather data."
    )
    parser.add_argument(
        "--input-filename",
        required=True,
        help="Input hourly weather CSV filename in data/raw/weather/hourly",
    )
    return parser.parse_args(args)


INPUT_DIR = WEATHER_HOURLY_DIRS["raw"]
OUTPUT_DIR = WEATHER_HOURLY_DIRS["staging"]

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


def clean_csv(
    input_path: Path, output_path: Path, month_abbr: str, year: str
) -> None:
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Output path is the same as the input path.")

    df = pd.read_csv(input_path, encoding="utf-8-sig", low_memory=False)
    df.columns = df.columns.str.strip()

    required = list(HOURLY_WEATHER_COLUMN_MAP) + DATE_PARTS
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing expected columns: {missing}")

    df["Date"] = pd.to_datetime(df[DATE_PARTS]).dt.strftime("%Y-%m-%d")

    df = df.rename(columns=HOURLY_WEATHER_COLUMN_MAP)[OUTPUT_ORDER]
    df.to_csv(output_path, index=False, encoding="utf-8-sig")

def main(args=None) -> None:
    config = parse_args(args)
    input_filename = config.input_filename

    try:
        parts = input_filename.replace(".csv", "").split("_")
        if len(parts) < 6:
            raise ValueError(
                f"Invalid input filename format: {input_filename!r}; expected "
                "en_climate_hourly_MB_<station-id>_mm-yyyy_P1H.csv."
            )
        month_year = parts[5]
        month_year_parts = month_year.split("-")
        if len(month_year_parts) != 2:
            raise ValueError(
                f"Invalid month-year segment: {month_year!r} in filename "
                f"{input_filename!r}; expected mm-yyyy."
            )
        month_num = int(month_year_parts[0])
        year = month_year_parts[1]
        if month_num not in MONTH_ABBR:
            raise ValueError(f"Invalid month number: {month_num}. Expected 1-12.")
        month_abbr = MONTH_ABBR[month_num]

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        input_path = INPUT_DIR / input_filename
        output_path = OUTPUT_DIR / f"Hourly-Weather-{month_abbr}-{year}.csv"
        clean_csv(input_path, output_path, month_abbr, year)
    except (OSError, ValueError, KeyError) as error:
        report_failure("Hourly Weather Cleaner", error)
        sys.exit(1)

    report_success(
        "Hourly Weather Cleaner",
        f"{output_path.name} was cleaned successfully.",
    )


if __name__ == "__main__":
    main()