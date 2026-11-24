import sys
from pathlib import Path

import pandas as pd

# Ensure the parent package is importable when running the script directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import MONTH_ABBR, MONTH_TO_SEASON

# Parse command-line arguments
if len(sys.argv) < 2:
    print(f"{'─' * 50}")
    print(f"Daily Weather Cleaner")
    print(f"{'─' * 50}")
    print(f"  Error:   Missing required argument: input_filename")
    print(f"  Usage:   python daily-weather-cleaner.py <input_filename>")
    print(f"{'─' * 50}")
    sys.exit(1)

_input_filename = sys.argv[1]

# Directory globals
INPUT_DIR = Path("data/raw/weather/daily")
OUTPUT_DIR = Path("data/staging/weather/daily")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Extract year from the input filename (en_climate_daily_MB_<station-id>_yyyy_P1D.csv)
_parts = _input_filename.replace(".csv", "").split("_")
if len(_parts) < 5:
    print(f"{'─' * 50}")
    print(f"Daily Weather Cleaner")
    print(f"{'─' * 50}")
    print(f"  Error:   Invalid input filename format: {_input_filename!r}")
    print(f"  Expected: en_climate_daily_MB_<station-id>_yyyy_P1D.csv")
    print(f"{'─' * 50}")
    sys.exit(1)
_year = _parts[5]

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
        print(f"{'─' * 50}")
        print(f"Daily Weather Cleaner")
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
        print(f"Daily Weather Cleaner")
        print(f"{'─' * 50}")
        print(f"  Error:   Missing expected columns: {missing}")
        print(f"{'─' * 50}")
        sys.exit(1)

    months = pd.to_numeric(df[MONTH_COLUMN], errors="coerce")
    df["_Season"] = months.map(lambda m: MONTH_TO_SEASON.get(MONTH_ABBR.get(m)))
    df = df[df["_Season"] == season].copy()
    df = df.drop(columns=["_Season"])

    df["Date"] = pd.to_datetime(df[DATE_PARTS]).dt.strftime("%Y-%m-%d")

    df = df.rename(columns=COLUMN_MAP)[OUTPUT_ORDER]
    df.to_csv(output_path, index=False, encoding="utf-8-sig")

    rows = len(df)
    if rows == 0:
        status = "No data for this season"
    else:
        status = "Completed"

    print(f"{'─' * 50}")
    print(f"Daily Weather Cleaner")
    print(f"{'─' * 50}")
    print(f"  Season:  {season}")
    print(f"  Input:   {input_path.name}")
    print(f"  Output:  {output_path.name}")
    print(f"  Rows:    {rows}")
    print(f"  Columns: {len(df.columns)}")
    print(f"  Status:  {status}")


def main() -> None:
    input_path = INPUT_DIR / _input_filename
    for season in sorted(set(MONTH_TO_SEASON.values())):
        output_path = OUTPUT_DIR / f"Daily-Weather-{season}-{_year}.csv"
        clean_csv(input_path, output_path, season)


if __name__ == "__main__":
    main()