import pandas as pd
import geopandas as gpd
from shapely import wkt
from shapely.validation import make_valid

BIG_CSV = r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Combined Dataset\clean-transit-file.csv"
NEIGHBORHOODS_CSV = r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Neighborhood\Neighbourhood.csv"
OUTPUT_CSV = r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Neighborhood\Stops-by-Neighborhood.csv"
CHUNK_SIZE = 500_000

STOP_COL = "Stop Number"
LON_COL = "Longitude"
LAT_COL = "Latitude"
NAME_COL = "Name"
GEOM_COL = "Location"

cols = [STOP_COL, LON_COL, LAT_COL]

parts = []
rows_read = 0
for chunk in pd.read_csv(BIG_CSV, usecols=cols, dtype={STOP_COL: str}, chunksize=CHUNK_SIZE):
    parts.append(chunk.drop_duplicates())
    rows_read += len(chunk)
    print(f"rows read: {rows_read:,}")

stops = pd.concat(parts, ignore_index=True).drop_duplicates()

conflicts = stops[stops.duplicated(STOP_COL, keep=False)]
if not conflicts.empty:
    print(f"WARNING: {conflicts[STOP_COL].nunique()} stops have more than one coordinate pair. First rows:")
    print(conflicts.sort_values(STOP_COL).head(20))
    stops = stops.drop_duplicates(STOP_COL, keep="first")

stops = stops.reset_index(drop=True)
print(f"unique stops: {len(stops):,}")

neigh = pd.read_csv(NEIGHBORHOODS_CSV)
geoms = neigh[GEOM_COL].apply(wkt.loads)
print("invalid polygons before repair:", int((~geoms.apply(lambda g: g.is_valid)).sum()))
geoms = geoms.apply(make_valid)
neigh = gpd.GeoDataFrame(neigh.drop(columns=[GEOM_COL]), geometry=geoms, crs="EPSG:4326")

stops_gdf = gpd.GeoDataFrame(
    stops,
    geometry=gpd.points_from_xy(stops[LON_COL], stops[LAT_COL]),
    crs="EPSG:4326",
)

joined = gpd.sjoin(stops_gdf, neigh[[NAME_COL, "geometry"]], how="left", predicate="intersects")

matches = joined.groupby(STOP_COL)[NAME_COL].agg(lambda s: sorted(set(s.dropna())))

lookup = matches.reset_index().rename(columns={NAME_COL: "matches"})
lookup["neighborhood"] = lookup["matches"].apply(lambda m: m[0] if m else None)
lookup["flagged"] = lookup["matches"].apply(lambda m: len(m) > 1)
lookup["all_neighborhoods"] = lookup["matches"].apply(lambda m: "; ".join(m) if len(m) > 1 else "")
lookup = lookup[[STOP_COL, "neighborhood", "flagged", "all_neighborhoods"]]
lookup.to_csv(OUTPUT_CSV, index=False)

print("stops with no neighborhood:", int(lookup["neighborhood"].isna().sum()))
print("stops flagged (matched different neighborhoods):", int(lookup["flagged"].sum()))
if lookup["flagged"].any():
    print(lookup[lookup["flagged"]].head(20))
print("saved to", OUTPUT_CSV)