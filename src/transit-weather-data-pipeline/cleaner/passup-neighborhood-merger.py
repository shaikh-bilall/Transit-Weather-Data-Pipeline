import argparse
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely import wkt
from shapely.validation import make_valid


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Match pass-up points to Winnipeg neighborhoods."
    )
    parser.add_argument(
        "--input-filename",
        required=True,
        help="Input pass-up CSV filename in data/staging/passup",
    )
    return parser.parse_args(args)


INPUT_DIR = Path("data/staging/passup")
NEIGHBORHOODS_CSV = Path("data/raw/neighborhood/Neighbourhood.csv")
OUTPUT_DIR = Path("data/processed/passup")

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
    result = result.rename(columns={NAME_COL: "neighborhood"})
    result.to_csv(output_path, index=False)

    return result, invalid_count


def main(args=None):
    config = parse_args(args)
    input_path = INPUT_DIR / config.input_filename
    output_path = build_output_path(input_path)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        result, invalid_count = match_neighborhoods(input_path, output_path)
    except FileNotFoundError as error:
        print(f"{'─' * 50}")
        print("PassUp Neighborhood Lookup")
        print(f"{'─' * 50}")
        print(f"  Error:   File not found: {error.filename}")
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