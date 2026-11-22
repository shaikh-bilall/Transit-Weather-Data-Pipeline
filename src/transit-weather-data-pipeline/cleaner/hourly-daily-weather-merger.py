import sys
from pathlib import Path

import pandas as pd
from pandas.errors import MergeError

INPUT_DIR = Path(r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Weather\WINNIPEG A CS")
HOURLY_FILE_NAMES = ["Hourly-Weather-Sep-2023.csv", "Hourly-Weather-Oct-2023.csv"]
DAILY_FILE_NAME = "Daily-Weather-Fall-2023.csv"
OUTPUT_SUFFIX = "-With-Snow"

HOURLY_PATHS = [INPUT_DIR / name for name in HOURLY_FILE_NAMES]
DAILY_PATH = INPUT_DIR / DAILY_FILE_NAME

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
    return hourly_path.with_name(f"{hourly_path.stem}{OUTPUT_SUFFIX}.csv")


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


def clean_and_merge(hourly_paths: list, daily_path: Path) -> None:
    daily = read_csv(daily_path)
    check_columns(daily, [JOIN_KEY, SNOW_COLUMN], "Daily")

    for hourly_path in hourly_paths:
        process_hourly_file(hourly_path, daily)


def main() -> None:
    clean_and_merge(HOURLY_PATHS, DAILY_PATH)


if __name__ == "__main__":
    main()