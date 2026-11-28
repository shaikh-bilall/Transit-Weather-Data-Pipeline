import argparse
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely import wkt
from shapely.validation import make_valid

PACKAGE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_DIR))

from utils import (
    NEIGHBORHOOD_DIRS,
    NEIGHBORHOOD_FILENAME,
    PASSUP_DIRS,
)


PASSUP_NEIGHBORHOOD_RENAME_MAP = {"Name": "neighborhood"}


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Match pass-up points to Winnipeg neighborhoods."
    )
    parser.add_argument(
        "--input-filename",
        required=True,
        help="Monthly pass-up CSV filename in data/staging/passup",
    )
    return parser.parse_args(args)


INPUT_DIR = PASSUP_DIRS["staging"]
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
OUTPUT_DIR = PASSUP_DIRS["processed"]

NAME_COL = "Name"
GEOM_COL = "Location"
LON_COL = "Longitude"
LAT_COL = "Latitude"


def build_output_path(input_path):
    return OUTPUT_DIR / f"{input_path.stem}-by-Neighborhood.csv"


def match_neighborhoods(input_path, output_path):
    neigh = pd.read_csv(NEIGHBORHOODS_CSV)

    geoms = neigh[GEOM_COL].apply(wkt.loads)
    invalid_count = int((~geoms.apply(lambda g: g.is_valid)).sum())
    geoms = geoms.apply(make_valid)

    neigh = gpd.GeoDataFrame(
        neigh.drop(columns=[GEOM_COL]), geometry=geoms, crs="EPSG:4326"
    )

    pts = pd.read_csv(input_path)
    pts_gdf = gpd.GeoDataFrame(
        pts,
        geometry=gpd.points_from_xy(pts[LON_COL], pts[LAT_COL]),
        crs="EPSG:4326",
    )

    joined = gpd.sjoin(
        pts_gdf, neigh[[NAME_COL, "geometry"]], how="left", predicate="intersects"
    )
    joined = joined[~joined.index.duplicated(keep="first")]

    result = pd.DataFrame(joined.drop(columns=["geometry", "index_right"]))
    result = result.rename(columns=PASSUP_NEIGHBORHOOD_RENAME_MAP)
    result.to_csv(output_path, index=False)

    return result, invalid_count


def main(args=None):
    config = parse_args(args)
    input_path = INPUT_DIR / config.input_filename
    output_path = build_output_path(input_path)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        if not INPUT_DIR.is_dir():
            raise FileNotFoundError(f"Pass-up input directory not found: {INPUT_DIR}.")
        if not input_path.is_file():
            raise FileNotFoundError(f"Pass-up input file not found: {input_path}.")
        if not NEIGHBORHOODS_CSV.is_file():
            raise FileNotFoundError(
                f"Neighborhood input file not found: {NEIGHBORHOODS_CSV}."
            )
        result, invalid_count = match_neighborhoods(input_path, output_path)
    except OSError as error:
        print(f"{'─' * 50}")
        print("PassUp Neighborhood Lookup")
        print(f"{'─' * 50}")
        print(f"  Error:   {error}")
        print(f"{'─' * 50}")
        sys.exit(1)
    except KeyError as error:
        print(f"{'─' * 50}")
        print("PassUp Neighborhood Lookup")
        print(f"{'─' * 50}")
        print(f"  Error:   Missing expected column: {error}")
        print(f"{'─' * 50}")
        sys.exit(1)

    no_neighborhood = int(result["neighborhood"].isna().sum())

    print(f"{'─' * 50}")
    print("PassUp Neighborhood Lookup")
    print(f"{'─' * 50}")
    print(f"  Invalid polygons repaired: {invalid_count}")
    print(f"  Input:   {input_path.name}")
    print(f"  Output:  {output_path.name}")
    print(f"  Total points:       {len(result):,}")
    print(f"  No neighborhood:    {no_neighborhood:,}")
    print("  Status:  Completed")


if __name__ == "__main__":
    main()