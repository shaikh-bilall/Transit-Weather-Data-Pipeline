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
)

STOP_CSV_DTYPES = {"Stop Number": str}
STOP_MATCH_RENAME_MAP = {"Name": "matches"}

BIG_CSV = STOPS_DIRS["processed"] / "Stops.csv"
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
OUTPUT_CSV = STOPS_DIRS["processed"] / "Stops-With-Neighborhoods.csv"
CHUNK_SIZE = 500_000

STOP_COL = "Stop Number"
LON_COL = "Longitude"
LAT_COL = "Latitude"
NAME_COL = "Name"
GEOM_COL = "Location"

OUTPUT_COLUMNS = [STOP_COL, "neighborhood", "flagged", "all_neighborhoods"]


def match_stops(stops_csv, neighborhoods_csv):
    cols = [STOP_COL, LON_COL, LAT_COL]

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
        print(f"  Rows read: {rows_read:,}")

    if not parts:
        return pd.DataFrame(columns=OUTPUT_COLUMNS), 0, 0

    stops = pd.concat(parts, ignore_index=True).drop_duplicates()

    missing_ids = stops[STOP_COL].str.strip().eq("")
    if missing_ids.any():
        raise ValueError(f"{int(missing_ids.sum())} stops have no Stop Number.")

    conflicts = stops[stops.duplicated(STOP_COL, keep=False)]
    if not conflicts.empty:
        print(
            f"  Warning: {conflicts[STOP_COL].nunique()} stops have duplicate "
            "Stop Numbers — keeping first occurrence."
        )
        stops = stops.drop_duplicates(STOP_COL, keep="first")

    stops = stops.reset_index(drop=True)
    print(f"  Unique stops: {len(stops):,}")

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
    print(f"  Invalid polygons repaired: {invalid_count}")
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

    lookup = matches.reset_index().rename(columns=STOP_MATCH_RENAME_MAP)
    lookup["neighborhood"] = lookup["matches"].apply(lambda m: m[0] if m else None)
    lookup["flagged"] = lookup["matches"].apply(lambda m: len(m) > 1)
    lookup["all_neighborhoods"] = lookup["matches"].apply(
        lambda m: "; ".join(m) if len(m) > 1 else ""
    )
    lookup = lookup[OUTPUT_COLUMNS]
    return lookup, invalid_count, invalid_coordinate_count


def main():
    try:
        if not BIG_CSV.is_file():
            raise FileNotFoundError(f"Stops input file not found: {BIG_CSV}.")
        if not NEIGHBORHOODS_CSV.is_file():
            raise FileNotFoundError(
                f"Neighborhood input file not found: {NEIGHBORHOODS_CSV}."
            )

        lookup, invalid_count, invalid_coordinate_count = match_stops(
            BIG_CSV, NEIGHBORHOODS_CSV
        )
        OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
        lookup.to_csv(OUTPUT_CSV, index=False)
    except OSError as error:
        print("-" * 50)
        print("Stop Neighborhood Lookup")
        print("-" * 50)
        print(f"  Error:   {error}")
        print("-" * 50)
        sys.exit(1)
    except KeyError as error:
        print("-" * 50)
        print("Stop Neighborhood Lookup")
        print("-" * 50)
        print(f"  Error:   Missing expected column: {error}")
        print("-" * 50)
        sys.exit(1)
    except ValueError as error:
        print("-" * 50)
        print("Stop Neighborhood Lookup")
        print("-" * 50)
        print(f"  Error:   Invalid input data: {error}")
        print("-" * 50)
        sys.exit(1)

    no_neighborhood = int(lookup["neighborhood"].isna().sum())
    flagged = int(lookup["flagged"].sum())

    print("-" * 50)
    print(f"Stop Neighborhood Lookup")
    print("-" * 50)
    print(f"  Input:   {Path(BIG_CSV).name}")
    print(f"  Output:  {Path(OUTPUT_CSV).name}")
    print(f"  Invalid polygons repaired: {invalid_count}")
    print(f"  Total stops:        {len(lookup):,}")
    print(f"  Invalid coordinates: {invalid_coordinate_count:,}")
    print(f"  No neighborhood:    {no_neighborhood:,}")
    print(f"  Flagged (multi):    {flagged:,}")
    print(f"  Status:  Completed")

if __name__ == "__main__":
    main()