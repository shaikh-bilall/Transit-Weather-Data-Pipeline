"""Match one month of pass-up points to the Winnipeg neighborhood they fall in."""

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.filenames import NEIGHBORHOOD_FILENAME
from utils.neighborhoods import join_neighborhoods, read_neighborhoods
from utils.paths import NEIGHBORHOOD_DIRS, PASSUP_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Pass-up Neighborhood Merger"
INPUT_DIR = PASSUP_DIRS["staging"]
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
OUTPUT_DIR = PASSUP_DIRS["processed"]

PASSUP_NEIGHBORHOOD_RENAME_MAP = {"Name": "Neighborhood Name"}


def parse_args(args=None):
    parser = argparse.ArgumentParser(description="Match pass-up points to Winnipeg neighborhoods.")
    parser.add_argument(
        "--input-filename", required=True, help="Monthly pass-up CSV filename in data/staging/passup"
    )
    return parser.parse_args(args)


def build_output_path(input_path):
    return OUTPUT_DIR / f"{input_path.stem}-by-Neighborhood.csv"


def match_neighborhoods(input_path, output_path):
    """Write the matched pass-ups; return (them, neighborhoods whose polygon was invalid)."""
    neighborhoods, invalid_count = read_neighborhoods(NEIGHBORHOODS_CSV)
    joined = join_neighborhoods(pd.read_csv(input_path), neighborhoods)
    result = joined[~joined.index.duplicated(keep="first")]
    result = pd.DataFrame(result.drop(columns=["geometry", "index_right"]))
    result = result.rename(columns=PASSUP_NEIGHBORHOOD_RENAME_MAP)
    result.to_csv(output_path, index=False)
    return result, invalid_count


def require_inputs(input_path):
    if not INPUT_DIR.is_dir():
        raise FileNotFoundError(f"Pass-up input directory not found: {INPUT_DIR}.")
    if not input_path.is_file():
        raise FileNotFoundError(f"Pass-up input file not found: {input_path}.")
    if not NEIGHBORHOODS_CSV.is_file():
        raise FileNotFoundError(f"Neighborhood input file not found: {NEIGHBORHOODS_CSV}.")


def main(args=None):
    config = parse_args(args)
    input_path = INPUT_DIR / config.input_filename
    output_path = build_output_path(input_path)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        require_inputs(input_path)
        match_neighborhoods(input_path, output_path)
    except (OSError, KeyError, ValueError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, f"{output_path.name} was merged successfully.")


if __name__ == "__main__":
    main()
