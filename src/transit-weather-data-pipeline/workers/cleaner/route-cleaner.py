"""Union an academic year's GTFS routes and their destinations into one processed CSV.

A route's destinations are the headsigns of its trips: routes.txt only names a
route's corridor ("Ness Express"), while each trip's headsign ("Polo Park") is
the destination the on-time data records. Each distinct (route, headsign) pair
is one row, the newest archive winning. A trip with an empty headsign has no
destination and is left out; a trip of a route missing from its archive's
routes.txt is an error.
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import routes_filename
from utils.gtfs_archives import published_gtfs_archives
from utils.gtfs_records import extract_gtfs_file, union_gtfs_records, write_gtfs_csv
from utils.paths import ROUTES_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Routes Cleaner"
ROUTES_FILENAME = "routes.txt"
TRIPS_FILENAME = "trips.txt"
ROUTE_ID_FIELD = "route_id"
HEADSIGN_FIELD = "trip_headsign"
ROUTE_KEY_FIELDS = (ROUTE_ID_FIELD, HEADSIGN_FIELD)
ROUTE_COLUMNS_TO_DROP = {
    "route_short_name",
    "route_url",
    "route_color",
    "route_text_color",
    "route_sort_order",
}
ROUTE_COLUMN_RENAME_MAP = {
    "route_id": "Route Number",
    "trip_headsign": "Route Destination",
    "agency_id": "Agency ID",
    "route_long_name": "Route Long Name",
    "route_desc": "Route Description",
    "route_type": "Route Type",
    "continuous_pickup": "Continuous Pickup",
    "continuous_drop_off": "Continuous Drop Off",
    "network_id": "Network ID",
}


def parse_args(args=None):
    parser = academic_year_parser(
        "Extract and union the GTFS routes and destinations of an academic year.", flag=True
    )
    return parser.parse_args(args)


def extract_route_files(zip_path, staging_dir=ROUTES_DIRS["staging"]):
    """Return (routes.txt path, trips.txt path)."""
    return (
        extract_gtfs_file(zip_path, ROUTES_FILENAME, staging_dir),
        extract_gtfs_file(zip_path, TRIPS_FILENAME, staging_dir),
    )


def _read_gtfs(path, required):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or any(f not in reader.fieldnames for f in required):
            raise ValueError(f"{Path(path).name} does not have the columns {list(required)}.")
        return list(reader.fieldnames), list(reader)


def _headsign_rows(trips, routes_by_id):
    """Return ({(route, headsign): row}, trips with no headsign, unknown route ids)."""
    rows = {}
    empty = 0
    unknown = set()
    for trip in trips:
        route_id = trip[ROUTE_ID_FIELD].strip()
        headsign = trip[HEADSIGN_FIELD].strip()
        if not headsign:
            empty += 1
            continue
        route = routes_by_id.get(route_id)
        if route is None:
            unknown.add(route_id)
            continue
        rows[(route_id, headsign)] = {**route, ROUTE_ID_FIELD: route_id, HEADSIGN_FIELD: headsign}
    return rows, empty, unknown


def route_destinations(archive, routes_path, trips_path):
    """Return (fieldnames, one row per (route, headsign), trips with no headsign)."""
    route_fields, routes = _read_gtfs(routes_path, (ROUTE_ID_FIELD,))
    _trip_fields, trips = _read_gtfs(trips_path, ROUTE_KEY_FIELDS)
    rows, empty, unknown = _headsign_rows(trips, {route[ROUTE_ID_FIELD]: route for route in routes})
    if unknown:
        raise ValueError(
            f"trips-{archive}.txt has trips of routes missing from routes-{archive}.txt: "
            f"{sorted(unknown)}."
        )
    fieldnames = [ROUTE_ID_FIELD, HEADSIGN_FIELD] + [f for f in route_fields if f != ROUTE_ID_FIELD]
    return fieldnames, [rows[key] for key in sorted(rows)], empty


def union_routes_to_csv(sources, year, processed_dir=ROUTES_DIRS["processed"]):
    """Write the year's routes from [(archive, routes path, trips path)].

    Return (path, route/destination pairs, trips with no headsign).
    """
    per_archive = []
    empty = 0
    for archive, routes_path, trips_path in sources:
        fieldnames, rows, archive_empty = route_destinations(archive, routes_path, trips_path)
        per_archive.append((archive, fieldnames, rows))
        empty += archive_empty
    columns, records = union_gtfs_records(
        per_archive, ROUTE_KEY_FIELDS, ROUTE_COLUMNS_TO_DROP, ROUTE_COLUMN_RENAME_MAP
    )
    destination = Path(processed_dir) / routes_filename(year)
    return destination, write_gtfs_csv(destination, columns, records), empty


def clean_routes(
    year,
    raw_dir=ROUTES_DIRS["raw"],
    staging_dir=ROUTES_DIRS["staging"],
    processed_dir=ROUTES_DIRS["processed"],
):
    """Return (path, route/destination pairs, trips with no headsign, archives used)."""
    sources = [
        (archive, *extract_route_files(zip_path, staging_dir))
        for archive, zip_path in published_gtfs_archives(year, raw_dir)
    ]
    path, count, empty = union_routes_to_csv(sources, year, processed_dir)
    return path, count, empty, [archive for archive, *_paths in sources]


def main(args=None):
    config = parse_args(args)
    try:
        path, count, empty, archives = clean_routes(config.year)
    except (OSError, ValueError, csv.Error) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    note = f" {empty} trip(s) with an empty headsign were left out." if empty else ""
    report_success(
        OPERATION,
        f"{path.name} ({count} route/destination pairs from {', '.join(archives)}) "
        f"was written successfully.{note}",
    )


if __name__ == "__main__":
    main()
