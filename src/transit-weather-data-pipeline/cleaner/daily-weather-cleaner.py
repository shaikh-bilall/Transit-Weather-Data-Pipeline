import sys
from pathlib import Path

import pandas as pd

# Parse command-line arguments
if len(sys.argv) < 4:
    sys.exit("Usage: python daily-weather-cleaner.py <input_filename> <input_subfolder> <output_subfolder>")

_input_filename = sys.argv[1]
_input_subfolder = sys.argv[2]
_output_subfolder = sys.argv[3]

# Directory globals
INPUT_DIR = Path("data/raw/weather") / _input_subfolder
OUTPUT_DIR = Path("data/staging/weather") / _output_subfolder
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Extract year from the input filename (en_climate_daily_MB_<station-id>_yyyy_P1D.csv)
_parts = _input_filename.replace(".csv", "").split("_")
if len(_parts) < 5:
    sys.exit(
        f"Invalid input filename format: {_input_filename!r}. "
        "Expected format: en_climate_daily_MB_<station-id>_yyyy_P1D.csv"
    )
_year = _parts[5]

FALL = [9, 10]
WINTER = [1, 2]
SEASONS = {"Fall": FALL, "Winter": WINTER}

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
    input_path = INPUT_DIR / _input_filename
    for season in SEASONS:
        output_path = OUTPUT_DIR / f"Daily-Weather-{season}-{_year}.csv"
        clean_csv(input_path, output_path, season)


if __name__ == "__main__":
    main()