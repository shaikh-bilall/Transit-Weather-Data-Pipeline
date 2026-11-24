import pandas as pd
import geopandas as gpd
import sys
from pathlib import Path
from shapely import wkt
from shapely.validation import make_valid

NEIGHBORHOODS_CSV = r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Neighborhood\Neighbourhood.csv"
POINTS_CSV = r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\PassUp\Transit-PassUps-Cleaned.csv"
OUTPUT_CSV = r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\PassUp\PassUps-by-Neighborhood.csv"

NAME_COL = "Name"
GEOM_COL = "Location"
LON_COL = "Longitude"
LAT_COL = "Latitude"

try:
    neigh = pd.read_csv(NEIGHBORHOODS_CSV)

    geoms = neigh[GEOM_COL].apply(wkt.loads)
    invalid_count = int((~geoms.apply(lambda g: g.is_valid)).sum())
    print(f"  Invalid polygons repaired: {invalid_count}")
    geoms = geoms.apply(make_valid)

    neigh = gpd.GeoDataFrame(neigh.drop(columns=[GEOM_COL]), geometry=geoms, crs="EPSG:4326")

    pts = pd.read_csv(POINTS_CSV)
    pts_gdf = gpd.GeoDataFrame(
        pts,
        geometry=gpd.points_from_xy(pts[LON_COL], pts[LAT_COL]),
        crs="EPSG:4326",
    )

    joined = gpd.sjoin(pts_gdf, neigh[[NAME_COL, "geometry"]], how="left", predicate="intersects")
    joined = joined[~joined.index.duplicated(keep="first")]

    result = pd.DataFrame(joined.drop(columns=["geometry", "index_right"]))
    result = result.rename(columns={NAME_COL: "neighborhood"})
    result.to_csv(OUTPUT_CSV, index=False)

    no_neighborhood = int(result["neighborhood"].isna().sum())

    print(f"{'─' * 50}")
    print(f"PassUp Neighborhood Lookup")
    print(f"{'─' * 50}")
    print(f"  Input:   {Path(POINTS_CSV).name}")
    print(f"  Output:  {Path(OUTPUT_CSV).name}")
    print(f"  Total points:       {len(result):,}")
    print(f"  No neighborhood:    {no_neighborhood:,}")
    print(f"  Status:  Completed")

except FileNotFoundError as e:
    print(f"{'─' * 50}")
    print(f"PassUp Neighborhood Lookup")
    print(f"{'─' * 50}")
    print(f"  Error:   File not found: {e.filename}")
    print(f"{'─' * 50}")
    sys.exit(1)
except KeyError as e:
    print(f"{'─' * 50}")
    print(f"PassUp Neighborhood Lookup")
    print(f"{'─' * 50}")
    print(f"  Error:   Missing expected column: {e}")
    print(f"{'─' * 50}")
    sys.exit(1)