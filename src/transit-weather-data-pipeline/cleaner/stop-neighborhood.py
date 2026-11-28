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
    STOP_CSV_DTYPES,
    STOP_MATCH_RENAME_MAP,
    TRANSIT_DIRS,
)  # noqa: E402

BIG_CSV = TRANSIT_DIRS["processed"] / "clean-transit-file.csv"
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["raw"] / NEIGHBORHOOD_FILENAME
OUTPUT_CSV = NEIGHBORHOOD_DIRS["staging"] / "Stops-by-Neighborhood.csv"
CHUNK_SIZE = 500_000

STOP_COL = "Stop Number"
LON_COL = "Longitude"
LAT_COL = "Latitude"
NAME_COL = "Name"
GEOM_COL = "Location"

try:
    cols = [STOP_COL, LON_COL, LAT_COL]

    parts = []
    rows_read = 0
    for chunk in pd.read_csv(
        BIG_CSV, usecols=cols, dtype=STOP_CSV_DTYPES, chunksize=CHUNK_SIZE
    ):
        parts.append(chunk.drop_duplicates())
        rows_read += len(chunk)
        print(f"  Rows read: {rows_read:,}")

    stops = pd.concat(parts, ignore_index=True).drop_duplicates()

    conflicts = stops[stops.duplicated(STOP_COL, keep=False)]
    if not conflicts.empty:
        print(f"  Warning: {conflicts[STOP_COL].nunique()} stops have duplicate coordinates — keeping first occurrence.")
        stops = stops.drop_duplicates(STOP_COL, keep="first")

    stops = stops.reset_index(drop=True)
    print(f"  Unique stops: {len(stops):,}")

    neigh = pd.read_csv(NEIGHBORHOODS_CSV)
    geoms = neigh[GEOM_COL].apply(wkt.loads)
    invalid_count = int((~geoms.apply(lambda g: g.is_valid)).sum())
    print(f"  Invalid polygons repaired: {invalid_count}")
    geoms = geoms.apply(make_valid)
    neigh = gpd.GeoDataFrame(neigh.drop(columns=[GEOM_COL]), geometry=geoms, crs="EPSG:4326")

    stops_gdf = gpd.GeoDataFrame(
        stops,
        geometry=gpd.points_from_xy(stops[LON_COL], stops[LAT_COL]),
        crs="EPSG:4326",
    )

    joined = gpd.sjoin(stops_gdf, neigh[[NAME_COL, "geometry"]], how="left", predicate="intersects")

    matches = joined.groupby(STOP_COL)[NAME_COL].agg(lambda s: sorted(set(s.dropna())))

    lookup = matches.reset_index().rename(columns=STOP_MATCH_RENAME_MAP)
    lookup["neighborhood"] = lookup["matches"].apply(lambda m: m[0] if m else None)
    lookup["flagged"] = lookup["matches"].apply(lambda m: len(m) > 1)
    lookup["all_neighborhoods"] = lookup["matches"].apply(lambda m: "; ".join(m) if len(m) > 1 else "")
    lookup = lookup[[STOP_COL, "neighborhood", "flagged", "all_neighborhoods"]]
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    lookup.to_csv(OUTPUT_CSV, index=False)

    no_neighborhood = int(lookup["neighborhood"].isna().sum())
    flagged = int(lookup["flagged"].sum())

    print(f"{'─' * 50}")
    print(f"Stop Neighborhood Lookup")
    print(f"{'─' * 50}")
    print(f"  Input:   {Path(BIG_CSV).name}")
    print(f"  Output:  {Path(OUTPUT_CSV).name}")
    print(f"  Total stops:        {len(lookup):,}")
    print(f"  No neighborhood:    {no_neighborhood:,}")
    print(f"  Flagged (multi):    {flagged:,}")
    print(f"  Status:  Completed")

except FileNotFoundError as e:
    print(f"{'─' * 50}")
    print(f"Stop Neighborhood Lookup")
    print(f"{'─' * 50}")
    print(f"  Error:   File not found: {e.filename}")
    print(f"{'─' * 50}")
    sys.exit(1)
except KeyError as e:
    print(f"{'─' * 50}")
    print(f"Stop Neighborhood Lookup")
    print(f"{'─' * 50}")
    print(f"  Error:   Missing expected column: {e}")
    print(f"{'─' * 50}")
    sys.exit(1)