import sys
from pathlib import Path

import pandas as pd

INPUT_DIR = Path(r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Weather")
INPUT_FILE_NAME = "2023-oct-hourly-weather.csv"
OUTPUT_FILE_NAME = "Hourly-Weather-Oct-2023.csv"

INPUT_PATH = INPUT_DIR / INPUT_FILE_NAME
OUTPUT_PATH = INPUT_DIR / OUTPUT_FILE_NAME

COLUMN_MAP = {
    "Longitude (x)": "Station Longitude",
    "Latitude (y)": "Station Latitude",
    "Station Name": "Station Name",
    "Climate ID": "Station Climate ID",
    "Time (UTC)": "Time (UTC)",
    "Temp (°C)": "Temperature (Celcius)",
    "Precip. Amount (mm)": "Precipitation (mm)",
    "Visibility (km)": "Visibility (km)",
    "Wind Chill": "Wind Chill",
}

DATE_PARTS = ["Year", "Month", "Day"]

OUTPUT_ORDER = [
    "Station Longitude",
    "Station Latitude",
    "Station Name",
    "Station Climate ID",
    "Date",
    "Time (UTC)",
    "Temperature (Celcius)",
    "Precipitation (mm)",
    "Visibility (km)",
    "Wind Chill",
]


def clean_csv(input_path: Path, output_path: Path) -> None:
    if input_path.resolve() == output_path.resolve():
        sys.exit("Output path is the same as the input path; refusing to overwrite.")

    df = pd.read_csv(input_path, encoding="utf-8-sig", low_memory=False)
    df.columns = df.columns.str.strip()

    required = list(COLUMN_MAP) + DATE_PARTS
    missing = [c for c in required if c not in df.columns]
    if missing:
        sys.exit(f"Missing expected columns: {missing}")

    df["Date"] = pd.to_datetime(df[DATE_PARTS]).dt.strftime("%Y-%m-%d")

    df = df.rename(columns=COLUMN_MAP)[OUTPUT_ORDER]
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"Saved {len(df)} rows and {len(df.columns)} columns to {output_path}")


def main() -> None:
    clean_csv(INPUT_PATH, OUTPUT_PATH)


if __name__ == "__main__":
    main()