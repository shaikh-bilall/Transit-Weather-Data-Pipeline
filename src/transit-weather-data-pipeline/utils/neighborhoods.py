"""Finding the Winnipeg neighborhood that a point falls in.

Some published neighborhood polygons are invalid; they are repaired before matching.
"""

import geopandas as gpd
import pandas as pd
from shapely import wkt
from shapely.validation import make_valid

CRS = "EPSG:4326"
NAME_COLUMN = "Name"
GEOMETRY_COLUMN = "Location"
LONGITUDE_COLUMN = "Longitude"
LATITUDE_COLUMN = "Latitude"


def read_neighborhoods(neighborhoods_csv):
    """Return (neighborhoods with repaired polygons, how many polygons were invalid)."""
    neighborhoods = pd.read_csv(neighborhoods_csv)
    geometries = neighborhoods[GEOMETRY_COLUMN].apply(wkt.loads)
    invalid_count = int((~geometries.apply(lambda geometry: geometry.is_valid)).sum())
    frame = gpd.GeoDataFrame(
        neighborhoods.drop(columns=[GEOMETRY_COLUMN]),
        geometry=geometries.apply(make_valid),
        crs=CRS,
    )
    return frame, invalid_count


def join_neighborhoods(points, neighborhoods):
    """Left-join each point to every neighborhood it intersects."""
    located = gpd.GeoDataFrame(
        points,
        geometry=gpd.points_from_xy(points[LONGITUDE_COLUMN], points[LATITUDE_COLUMN]),
        crs=CRS,
    )
    return gpd.sjoin(
        located, neighborhoods[[NAME_COLUMN, "geometry"]], how="left", predicate="intersects"
    )
