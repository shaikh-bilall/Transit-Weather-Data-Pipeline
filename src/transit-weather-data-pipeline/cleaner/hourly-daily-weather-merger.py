import sys
from pathlib import Path

import pandas as pd
from pandas.errors import MergeError

# Ensure the parent package is importable when running the script directly
sys.path.insert(0, str(Path(__file__).resolve().parent))

from utils import MONTH_ABBR, MONTH_TO_SEASON

# Parse command-line arguments
if len(sys.argv) < 2:
    sys.exit("Usage: python hourly-daily-weather-merger.py <daily_filename>")

_daily_filename = sys.argv[1]

# Hardcoded directory globals
DAILY_INPUT_DIR = Path("data/staging/weather/daily")
HOURLY_INPUT_DIR = Path("data/staging/weather/hourly")
OUTPUT_DIR = Path("data/processed/weather")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Parse year and season from the daily filename (e.g., Daily-Weather-Fall-2023.csv)
_filename_stem = _daily_filename.replace(".csv", "")
_parts = _filename_stem.split("-")
if len(_parts) < 4 or _parts[0] != "Daily" or _parts[1] != "Weather":
    sys.exit(
        f"Invalid daily filename format: {_daily_filename!r}. "
        "Expected format: Daily-Weather-<Season>-<Year>.csv"
    )
_season = _parts[2]
_year = _parts[3]

# Determine which months belong to the parsed season
SEASON_MONTHS = [abbr for abbr, s in MONTH_TO_SEASON.items() if s == _season]
if not SEASON_MONTHS:
    sys.exit(f"No months found for season: {_season!r}")

# Discover matching hourly files in the hourly staging directory
def discover_hourly_files() -> list:
    """Scan hourly staging dir for files matching the parsed year and season months."""
    matched = []
    for month_abbr in SEASON_MONTHS:
        expected = f"Hourly-Weather-{month_abbr}-{_year}.csv"
        candidate = HOURLY_INPUT_DIR / expected
        if candidate.exists():
            matched.append(candidate)
    return matched

HOURLY_PATHS = discover_hourly_files()
if not HOURLY_PATHS:
    sys.exit(
        f"No matching hourly files found in {HOURLY_INPUT_DIR} "
        f"for season {_season!r} and year {_year!r}. "
        f"Expected months: {SEASON_MONTHS}."
    )

# Extract actual months covered by matched hourly files
matched_months = []
for path in HOURLY_PATHS:
    # Parse month abbreviation from filename: Hourly-Weather-{MonthAbbr}-{Year}.csv
    stem = path.stem  # e.g., "Hourly-Weather-Sep-2023"
    file_parts = stem.split("-")
    if len(file_parts) >= 3:
        matched_months.append(file_parts[2])

DAILY_PATH = DAILY_INPUT_DIR / _daily_filename

JOIN_KEY = "Date"
SNOW_COLUMN = "Snow On Ground (cm)"

KEY_DTYPES = {"Date": str}


def read_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8-sig", low_memory=False, dtype=KEY_DTYPES)
    df.columns = df.columns.str.strip()
    return df


def check_columns(df: pd.DataFrame, required: list, name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        sys.exit(f"{name} file is missing columns: {missing}")


def build_output_path(hourly_path: Path) -> Path:
    return OUTPUT_DIR / f"{hourly_path.stem}-With-Snow.csv"


def filter_daily_by_months(daily: pd.DataFrame, months: list) -> pd.DataFrame:
    """Filter daily data to only include dates belonging to the matched months."""
    # Build a set of month strings (e.g., "09", "10") from month abbreviations
    month_nums = []
    for abbr in months:
        for num, a in MONTH_ABBR.items():
            if a == abbr:
                month_nums.append(num)
                break
    month_strs = [f"{m:02d}" for m in month_nums]
    
    # Filter by month in the Date column (format: "YYYY-MM-DD")
    mask = daily[JOIN_KEY].str[5:7].isin(month_strs)
    return daily[mask]


def merge_snow(hourly: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    daily_slim = daily[[JOIN_KEY, SNOW_COLUMN]]
    try:
        return hourly.merge(daily_slim, on=JOIN_KEY, how="left", validate="many_to_one")
    except MergeError:
        sys.exit(f"Daily file has more than one row per {JOIN_KEY}; cannot merge safely.")


def process_hourly_file(hourly_path: Path, daily: pd.DataFrame) -> None:
    output_path = build_output_path(hourly_path)
    if output_path.resolve() == hourly_path.resolve():
        sys.exit("Output path matches an input path; refusing to overwrite.")

    hourly = read_csv(hourly_path)
    check_columns(hourly, [JOIN_KEY], f"Hourly ({hourly_path.name})")

    merged = merge_snow(hourly, daily)
    merged.to_csv(output_path, index=False, encoding="utf-8-sig")

    unmatched = merged[SNOW_COLUMN].isna().sum()
    print(f"{hourly_path.name}: saved {len(merged)} rows to {output_path.name}, rows with no snow value: {unmatched}")


def clean_and_merge(hourly_paths: list, daily_path: Path, months: list) -> None:
    daily = read_csv(daily_path)
    check_columns(daily, [JOIN_KEY, SNOW_COLUMN], "Daily")

    # Filter daily data to only include matched months
    daily_filtered = filter_daily_by_months(daily, months)

    for hourly_path in hourly_paths:
        process_hourly_file(hourly_path, daily_filtered)


def main() -> None:
    clean_and_merge(HOURLY_PATHS, DAILY_PATH, matched_months)


if __name__ == "__main__":
    main()