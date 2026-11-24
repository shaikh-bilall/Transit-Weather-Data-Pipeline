import sys
from pathlib import Path

import pandas as pd

# Ensure the parent package is importable when running the script directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import MONTH_ABBR

# Parse command-line arguments
if len(sys.argv) < 2:
    print(f"{'─' * 50}")
    print(f"Hourly Weather Cleaner")
    print(f"{'─' * 50}")
    print(f"  Error:   Missing required argument: input_filename")
    print(f"  Usage:   python hourly-weather-cleaner.py <input_filename>")
    print(f"{'─' * 50}")
    sys.exit(1)

_input_filename = sys.argv[1]

# Directory globals
INPUT_DIR = Path("data/raw/weather/hourly")
OUTPUT_DIR = Path("data/staging/weather/hourly")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Extract month and year from the input filename (en_climate_hourly_MB_<station-id>_mm-yyyy_P1H.csv)
_parts = _input_filename.replace(".csv", "").split("_")
if len(_parts) < 7:
    print(f"{'─' * 50}")
    print(f"Hourly Weather Cleaner")
    print(f"{'─' * 50}")
    print(f"  Error:   Invalid input filename format: {_input_filename!r}")
    print(f"  Expected: en_climate_hourly_MB_<station-id>_mm-yyyy_P1H.csv")
    print(f"{'─' * 50}")
    sys.exit(1)
_mm_yyyy = _parts[5]
_mm_yyyy_parts = _mm_yyyy.split("-")
if len(_mm_yyyy_parts) != 2:
    print(f"{'─' * 50}")
    print(f"Hourly Weather Cleaner")
    print(f"{'─' * 50}")
    print(f"  Error:   Invalid month-year segment: {_mm_yyyy!r} in filename {_input_filename!r}")
    print(f"  Expected: mm-yyyy")
    print(f"{'─' * 50}")
    sys.exit(1)
_month_num = int(_mm_yyyy_parts[0])
_year = _mm_yyyy_parts[1]
if _month_num not in MONTH_ABBR:
    print(f"{'─' * 50}")
    print(f"Hourly Weather Cleaner")
    print(f"{'─' * 50}")
    print(f"  Error:   Invalid month number: {_month_num}. Expected 1–12.")
    print(f"{'─' * 50}")
    sys.exit(1)
_month_abbr = MONTH_ABBR[_month_num]

# Construct paths
INPUT_PATH = INPUT_DIR / _input_filename
OUTPUT_PATH = OUTPUT_DIR / f"Hourly-Weather-{_month_abbr}-{_year}.csv"

# noinspection SpellCheckingInspection
COLUMN_MAP = {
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


def clean_csv(input_path: Path, output_path: Path) -> None:
    if input_path.resolve() == output_path.resolve():
        print(f"{'─' * 50}")
        print(f"Hourly Weather Cleaner")
        print(f"{'─' * 50}")
        print(f"  Error:   Output path is the same as the input path.")
        print(f"{'─' * 50}")
        sys.exit(1)

    df = pd.read_csv(input_path, encoding="utf-8-sig", low_memory=False)
    df.columns = df.columns.str.strip()

    required = list(COLUMN_MAP) + DATE_PARTS
    missing = [c for c in required if c not in df.columns]
    if missing:
        print(f"{'─' * 50}")
        print(f"Hourly Weather Cleaner")
        print(f"{'─' * 50}")
        print(f"  Error:   Missing expected columns: {missing}")
        print(f"{'─' * 50}")
        sys.exit(1)

    df["Date"] = pd.to_datetime(df[DATE_PARTS]).dt.strftime("%Y-%m-%d")

    df = df.rename(columns=COLUMN_MAP)[OUTPUT_ORDER]
    df.to_csv(output_path, index=False, encoding="utf-8-sig")

    print(f"{'─' * 50}")
    print(f"Hourly Weather Cleaner")
    print(f"{'─' * 50}")
    print(f"  Month:   {_month_abbr}")
    print(f"  Year:    {_year}")
    print(f"  Input:   {input_path.name}")
    print(f"  Output:  {output_path.name}")
    print(f"  Rows:    {len(df)}")
    print(f"  Columns: {len(df.columns)}")
    print(f"  Status:  Completed")


def main() -> None:
    clean_csv(INPUT_PATH, OUTPUT_PATH)


if __name__ == "__main__":
    main()