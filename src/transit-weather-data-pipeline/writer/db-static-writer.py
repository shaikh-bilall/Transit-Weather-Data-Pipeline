"""Write the Neighborhood, BusStop and BusRoute tables to data/db/.

BusStop and BusRoute are the union of every academic year's processed stops and
routes; a stop listed by several years takes the newest year's row. A BusStop
whose neighborhood isn't in Neighborhood, or that has none, is dropped.
"""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contract.foreign_keys import foreign_key_filter
from contract.schema import load_schema
from contract.table_files import single_filename, write_table_csv
from contract.tables import check_mapping
from dbwrite.source_rows import project_rows
from dbwrite.yearly_union import union_yearly_rows, yearly_files
from utils.cli import add_schema_argument
from utils.csv_checks import allow_long_fields
from utils.filenames import NEIGHBORHOOD_FILENAME
from utils.paths import DB_DIRS, DB_SCHEMA_SQL, NEIGHBORHOOD_DIRS, ROUTES_DIRS, STOPS_DIRS
from utils.reporting import report_failure, report_success
from utils.route_destinations import ROUTE_DESTINATION_COLUMN, ROUTE_NUMBER_COLUMN

OPERATION = "Database Static Writer"
NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
STOPS_DIR = STOPS_DIRS["processed"]
ROUTES_DIR = ROUTES_DIRS["processed"]
OUTPUT_DIR = DB_DIRS["processed"]
YEARLY_STOPS_PATTERN = r"Stops-With-Neighborhoods-(\d{4})\.csv"
YEARLY_ROUTES_PATTERN = r"Routes-(\d{4})\.csv"

NEIGHBORHOOD_COLUMN_MAP = {
    "Name": "Name",
    "NeighborhoodID": "ID",
    "Polygon": "Location",
}
BUS_ROUTE_COLUMN_MAP = {
    "RouteNumber": ROUTE_NUMBER_COLUMN,
    "RouteDestination": ROUTE_DESTINATION_COLUMN,
}
BUS_STOP_COLUMN_MAP = {
    "StopNumber": "Stop Number",
    "StopName": "Stop Name",
    "Latitude": "Latitude",
    "Longitude": "Longitude",
    "NeighborhoodName": "Neighborhood Name",
}

allow_long_fields()


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Write the Neighborhood, BusStop and BusRoute tables to data/db/."
    )
    add_schema_argument(parser)
    return parser.parse_args(args)


def bus_stop_rows(table, stops_dir, existing_path):
    return union_yearly_rows(
        table, BUS_STOP_COLUMN_MAP, ("StopNumber",),
        yearly_files(stops_dir, YEARLY_STOPS_PATTERN), existing_path,
        f"Stops-With-Neighborhoods-<Year>.csv in {stops_dir}",
    )


def bus_route_rows(table, routes_dir, existing_path):
    return union_yearly_rows(
        table, BUS_ROUTE_COLUMN_MAP, ("RouteNumber", "RouteDestination"),
        yearly_files(routes_dir, YEARLY_ROUTES_PATTERN), existing_path,
        f"Routes-<Year>.csv in {routes_dir}",
    )


def table_sources(tables, neighborhoods_csv, stops_dir, routes_dir, output_dir):
    """Return ({table: rows}, {dataset: years used})."""
    bus_stop = tables["BusStop"]
    bus_route = tables["BusRoute"]
    check_mapping(bus_stop, BUS_STOP_COLUMN_MAP)
    check_mapping(bus_route, BUS_ROUTE_COLUMN_MAP)
    stops, stop_years = bus_stop_rows(bus_stop, stops_dir, output_dir / single_filename("BusStop"))
    routes, route_years = bus_route_rows(bus_route, routes_dir, output_dir / single_filename("BusRoute"))
    sources = {
        "Neighborhood": project_rows(tables["Neighborhood"], NEIGHBORHOOD_COLUMN_MAP, neighborhoods_csv),
        "BusStop": stops,
        "BusRoute": routes,
    }
    return sources, {"stops": stop_years, "routes": route_years}


def write_tables(tables, sources, output_dir):
    """Return ({table: rows written}, {table: ForeignKeyFilter})."""
    counts, filters = {}, {}
    # FIXME: relies on schema.sql declaring every parent table before the tables
    # that reference it, so each table's parents are written before it is filtered.
    for name in [n for n in tables if n in sources]:
        filters[name] = foreign_key_filter(tables, name, output_dir)
        counts[name] = write_table_csv(
            output_dir / single_filename(name),
            tables[name].csv_columns,
            filters[name].filter(sources[name]),
        )
    return counts, filters


def write_static_tables(
    schema_path=DB_SCHEMA_SQL,
    neighborhoods_csv=NEIGHBORHOODS_CSV,
    stops_dir=STOPS_DIR,
    output_dir=OUTPUT_DIR,
    routes_dir=ROUTES_DIR,
):
    """Return (rows written per table, years per dataset, {table: ForeignKeyFilter})."""
    tables = load_schema(schema_path)
    output_dir = Path(output_dir)
    neighborhoods_csv = Path(neighborhoods_csv)
    if not neighborhoods_csv.is_file():
        raise FileNotFoundError(f"Neighborhood source file not found: {neighborhoods_csv}.")
    sources, years = table_sources(tables, neighborhoods_csv, stops_dir, routes_dir, output_dir)
    counts, filters = write_tables(tables, sources, output_dir)
    return counts, years, filters


def describe_result(counts, years, filters):
    dropped = "".join(
        f" {name}: dropped {f.describe()}." for name, f in filters.items() if f.dropped_rows
    )
    written = ", ".join(f"{single_filename(t)} ({n} rows)" for t, n in counts.items())
    return (
        f"{written} were written successfully (stops of {', '.join(map(str, years['stops']))}; "
        f"routes of {', '.join(map(str, years['routes']))}).{dropped}"
    )


def main(args=None):
    config = parse_args(args)
    try:
        counts, years, filters = write_static_tables(schema_path=config.schema)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, describe_result(counts, years, filters))


if __name__ == "__main__":
    main()
