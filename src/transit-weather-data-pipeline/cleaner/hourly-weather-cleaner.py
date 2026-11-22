import sys
from pathlib import Path

import pandas as pd

# Ensure the parent package is importable when running the script directly
sys.path.insert(0, str(Path(__file__).resolve().parent))

from utils import MONTH_ABBR

# Parse command-line arguments
if len(sys.argv) < 4:
    sys.exit("Usage: python hourly-weather-cleaner.py <input_filename> <input_subfolder> <output_subfolder>")

_input_filename = sys.argv[1]
_input_subfolder = sys.argv[2]
_output_subfolder = sys.argv[3]

# Directory globals
INPUT_DIR = Path("data/raw/weather") / _input_subfolder
OUTPUT_DIR = Path("data/staging/weather") / _output_subfolder
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Extract month and year from the input filename (en_climate_hourly_MB_<station-id>_mm-yyyy_P1H.csv)
_parts = _input_filename.replace(".csv", "").split("_")
if len(_parts) < 7:
    sys.exit(
        f"Invalid input filename format: {_input_filename!r}. "
        "Expected format: en_climate_hourly_MB_<station-id>_mm-yyyy_P1H.csv"
    )
_mm_yyyy = _parts[5]
_mm_yyyy_parts = _mm_yyyy.split("-")
if len(_mm_yyyy_parts) != 2:
    sys.exit(
        f"Invalid month-year segment: {_mm_yyyy!r} in filename {_input_filename!r}. "
        "Expected 'mm-yyyy'."
    )
_month_num = int(_mm_yyyy_parts[0])
_year = _mm_yyyy_parts[1]
if _month_num not in MONTH_ABBR:
    sys.exit(f"Invalid month number: {_month_num}. Expected 1–12.")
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