"""Match an academic year's stops to the Winnipeg neighborhood each falls in.

A stop inside several neighborhoods takes the first name alphabetically; a stop
with out-of-range coordinates keeps no coordinates and no neighborhood.
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import NEIGHBORHOOD_FILENAME, merged_stops_filename, stops_filename
from utils.neighborhoods import NAME_COLUMN, join_neighborhoods, read_neighborhoods
from utils.paths import NEIGHBORHOOD_DIRS, STOPS_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Stop Neighborhood Merger"
STAGING_DIR = STOPS_DIRS["staging"]
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
OUTPUT_DIR = STOPS_DIRS["processed"]
CHUNK_SIZE = 500_000

STOP_COL = "Stop Number"
STOP_NAME_COL = "Stop Name"
LON_COL = "Longitude"
LAT_COL = "Latitude"
NEIGHBORHOOD_COL = "Neighborhood Name"
STOP_CSV_DTYPES = {STOP_COL: str}
INPUT_COLUMNS = [STOP_COL, STOP_NAME_COL, LON_COL, LAT_COL]
OUTPUT_COLUMNS = [STOP_COL, STOP_NAME_COL, NEIGHBORHOOD_COL, LON_COL, LAT_COL]


def parse_args(args=None):
    parser = academic_year_parser("Match an academic year's stops to Winnipeg neighborhoods.", flag=True)
    return parser.parse_args(args)


def read_stops(stops_csv):
    """Return the distinct stops, one row per stop number, or None if there are none."""
    chunks = [
        chunk.drop_duplicates()
        for chunk in pd.read_csv(
            stops_csv, usecols=INPUT_COLUMNS, dtype=STOP_CSV_DTYPES, chunksize=CHUNK_SIZE, keep_default_na=False
        )
    ]
    if not chunks:
        return None
    stops = pd.concat(chunks, ignore_index=True).drop_duplicates()
    missing_ids = stops[STOP_COL].str.strip().eq("")
    if missing_ids.any():
        raise ValueError(f"{int(missing_ids.sum())} stops have no Stop Number.")
    return stops.drop_duplicates(STOP_COL, keep="first").reset_index(drop=True)


def blank_invalid_coordinates(stops):
    """Return how many stops had out-of-range coordinates, after blanking them."""
    stops[LON_COL] = pd.to_numeric(stops[LON_COL], errors="coerce")
    stops[LAT_COL] = pd.to_numeric(stops[LAT_COL], errors="coerce")
    valid = stops[LON_COL].between(-180, 180) & stops[LAT_COL].between(-90, 90)
    stops.loc[~valid, [LON_COL, LAT_COL]] = float("nan")
    return int((~valid).sum())


def neighborhood_by_stop(stops, neighborhoods):
    joined = join_neighborhoods(stops, neighborhoods)
    names = joined.groupby(STOP_COL)[NAME_COLUMN].agg(lambda s: sorted(set(s.dropna())))
    return names.apply(lambda found: found[0] if found else None)


def match_stops(stops_csv, neighborhoods_csv):
    """Return (stops with neighborhoods, invalid polygons, stops with invalid coordinates)."""
    stops = read_stops(stops_csv)
    if stops is None:
        return pd.DataFrame(columns=OUTPUT_COLUMNS), 0, 0
    invalid_coordinate_count = blank_invalid_coordinates(stops)
    neighborhoods, invalid_count = read_neighborhoods(neighborhoods_csv)
    lookup = stops.copy()
    lookup[NEIGHBORHOOD_COL] = lookup[STOP_COL].map(neighborhood_by_stop(stops, neighborhoods))
    return lookup[OUTPUT_COLUMNS], invalid_count, invalid_coordinate_count


def require_inputs(stops_csv):
    if not stops_csv.is_file():
        raise FileNotFoundError(f"Stops input file not found: {stops_csv}.")
    if not NEIGHBORHOODS_CSV.is_file():
        raise FileNotFoundError(f"Neighborhood input file not found: {NEIGHBORHOODS_CSV}.")


def main(args=None):
    config = parse_args(args)
    stops_csv = STAGING_DIR / stops_filename(config.year)
    output_csv = OUTPUT_DIR / merged_stops_filename(config.year)
    try:
        require_inputs(stops_csv)
        lookup, _invalid_polygons, _invalid_coordinates = match_stops(stops_csv, NEIGHBORHOODS_CSV)
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        lookup.to_csv(output_csv, index=False)
    except (OSError, KeyError, ValueError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, f"{output_csv.name} was merged successfully.")


if __name__ == "__main__":
    main()
