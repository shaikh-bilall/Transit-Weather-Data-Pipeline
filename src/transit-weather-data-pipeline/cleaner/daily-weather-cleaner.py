import sys
from pathlib import Path

import pandas as pd

INPUT_DIR = Path(r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Weather")
INPUT_FILE_NAME = "2024-daily-weather.csv"

FALL = [9, 10]
WINTER = [1, 2]
SEASONS = {"Fall": FALL, "Winter": WINTER}

SEASON = "Winter"  # Change this to "Fall" or "Winter" as needed

OUTPUT_FILE_NAME = f"Daily-Weather-{SEASON}-2024.csv"

INPUT_PATH = INPUT_DIR / INPUT_FILE_NAME
OUTPUT_PATH = INPUT_DIR / OUTPUT_FILE_NAME

MONTH_COLUMN = "Month"
DATE_PARTS = ["Year", "Month", "Day"]

COLUMN_MAP = {
    "Longitude (x)": "Station Longitude",
    "Latitude (y)": "Station Latitude",
    "Station Name": "Station Name",
    "Climate ID": "Station Climate ID",
    "Snow on Grnd (cm)": "Snow On Ground (cm)",
}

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
        sys.exit("Output path is the same as the input path; refusing to overwrite.")

    if season not in SEASONS:
        sys.exit(f"Unknown season '{season}'. Choose from: {list(SEASONS)}")

    df = pd.read_csv(input_path, encoding="utf-8-sig", low_memory=False)
    df.columns = df.columns.str.strip()

    required = list(COLUMN_MAP) + DATE_PARTS
    missing = [c for c in required if c not in df.columns]
    if missing:
        sys.exit(f"Missing expected columns: {missing}")

    months = pd.to_numeric(df[MONTH_COLUMN], errors="coerce")
    df = df[months.isin(SEASONS[season])].copy()

    df["Date"] = pd.to_datetime(df[DATE_PARTS]).dt.strftime("%Y-%m-%d")

    df = df.rename(columns=COLUMN_MAP)[OUTPUT_ORDER]
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"Season: {season} (months {SEASONS[season]})")
    print(f"Saved {len(df)} rows and {len(df.columns)} columns to {output_path}")


def main() -> None:
    clean_csv(INPUT_PATH, OUTPUT_PATH, SEASON)


if __name__ == "__main__":
    main()