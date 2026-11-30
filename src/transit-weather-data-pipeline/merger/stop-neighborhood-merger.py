import argparse

import pandas as pd
import geopandas as gpd
import sys
from pathlib import Path
from shapely import wkt
from shapely.validation import make_valid

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import (
    NEIGHBORHOOD_DIRS,
    NEIGHBORHOOD_FILENAME,
    STOPS_DIRS,
    merged_stops_filename,
    report_failure,
    report_success,
    stops_filename,
)

STOP_CSV_DTYPES = {"Stop Number": str}

STAGING_DIR = STOPS_DIRS["staging"]
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
OUTPUT_DIR = STOPS_DIRS["processed"]
CHUNK_SIZE = 500_000

STOP_COL = "Stop Number"
STOP_NAME_COL = "Stop Name"
LON_COL = "Longitude"
LAT_COL = "Latitude"
NAME_COL = "Name"
NEIGHBORHOOD_COL = "Neighborhood Name"
GEOM_COL = "Location"

OUTPUT_COLUMNS = [STOP_COL, STOP_NAME_COL, NEIGHBORHOOD_COL, LON_COL, LAT_COL]


def match_stops(stops_csv, neighborhoods_csv):
    cols = [STOP_COL, STOP_NAME_COL, LON_COL, LAT_COL]

    parts = []
    rows_read = 0
    for chunk in pd.read_csv(
        stops_csv,
        usecols=cols,
        dtype=STOP_CSV_DTYPES,
        chunksize=CHUNK_SIZE,
        keep_default_na=False,
    ):
        parts.append(chunk.drop_duplicates())
        rows_read += len(chunk)

    if not parts:
        return pd.DataFrame(columns=OUTPUT_COLUMNS), 0, 0

    stops = pd.concat(parts, ignore_index=True).drop_duplicates()

    missing_ids = stops[STOP_COL].str.strip().eq("")
    if missing_ids.any():
        raise ValueError(f"{int(missing_ids.sum())} stops have no Stop Number.")

    conflicts = stops[stops.duplicated(STOP_COL, keep=False)]
    if not conflicts.empty:
        stops = stops.drop_duplicates(STOP_COL, keep="first")

    stops = stops.reset_index(drop=True)

    stops[LON_COL] = pd.to_numeric(stops[LON_COL], errors="coerce")
    stops[LAT_COL] = pd.to_numeric(stops[LAT_COL], errors="coerce")
    valid_coordinates = (
        stops[LON_COL].between(-180, 180)
        & stops[LAT_COL].between(-90, 90)
    )
    invalid_coordinate_count = int((~valid_coordinates).sum())
    stops.loc[~valid_coordinates, [LON_COL, LAT_COL]] = float("nan")

    neigh = pd.read_csv(neighborhoods_csv)
    geoms = neigh[GEOM_COL].apply(wkt.loads)
    invalid_count = int((~geoms.apply(lambda g: g.is_valid)).sum())
    geoms = geoms.apply(make_valid)
    neigh = gpd.GeoDataFrame(
        neigh.drop(columns=[GEOM_COL]), geometry=geoms, crs="EPSG:4326"
    )

    stops_gdf = gpd.GeoDataFrame(
        stops,
        geometry=gpd.points_from_xy(stops[LON_COL], stops[LAT_COL]),
        crs="EPSG:4326",
    )

    joined = gpd.sjoin(
        stops_gdf,
        neigh[[NAME_COL, "geometry"]],
        how="left",
        predicate="intersects",
    )

    matches = joined.groupby(STOP_COL)[NAME_COL].agg(
        lambda s: sorted(set(s.dropna()))
    )

    neighborhood_lookup = matches.apply(lambda names: names[0] if names else None)
    lookup = stops.copy()
    lookup[NEIGHBORHOOD_COL] = lookup[STOP_COL].map(neighborhood_lookup)
    lookup = lookup[OUTPUT_COLUMNS]
    return lookup, invalid_count, invalid_coordinate_count


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Match an academic year's stops to Winnipeg neighborhoods."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def main(args=None):
    config = parse_args(args)
    big_csv = STAGING_DIR / stops_filename(config.year)
    output_csv = OUTPUT_DIR / merged_stops_filename(config.year)
    try:
        if not big_csv.is_file():
            raise FileNotFoundError(f"Stops input file not found: {big_csv}.")
        if not NEIGHBORHOODS_CSV.is_file():
            raise FileNotFoundError(
                f"Neighborhood input file not found: {NEIGHBORHOODS_CSV}."
            )

        lookup, invalid_count, invalid_coordinate_count = match_stops(
            big_csv, NEIGHBORHOODS_CSV
        )
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        lookup.to_csv(output_csv, index=False)
    except (OSError, KeyError, ValueError) as error:
        report_failure("Stop Neighborhood Merger", error)
        sys.exit(1)

    report_success(
        "Stop Neighborhood Merger",
        f"{output_csv.name} was merged successfully.",
    )

if __name__ == "__main__":
    main()