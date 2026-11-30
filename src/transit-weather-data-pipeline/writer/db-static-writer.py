"""Write the Neighborhood, BusStop and BusRoute tables to data/db/.

BusStop is the union of every academic year's processed stops
(data/processed/stops/Stops-With-Neighborhoods-<Year>.csv). A stop listed by
several years' GTFS archives takes the newest year's row. BusRoute is the union
of every academic year's (Route Number, Route Destination) pairs
(data/processed/routes/Routes-<Year>.csv). Rows already in data/db/ that no
present year lists are kept, so adding a year never drops another year's rows.

Every table is written in schema order and its rows are checked against the
foreign keys of schema.sql (db_contract.ForeignKeyFilter): a BusStop whose
neighborhood isn't in Neighborhood, or that has none, is dropped.
"""

import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils import load_db_contract

load_db_contract()  # registers contract/db-contract.py as db_contract

from db_contract import (
    as_float_field,
    check_mapping,
    foreign_key_filter,
    load_schema,
    read_table_rows,
    single_filename,
    write_table_csv,
)
from utils import (
    DB_DIRS,
    DB_SCHEMA_SQL,
    NEIGHBORHOOD_DIRS,
    NEIGHBORHOOD_FILENAME,
    ROUTE_DESTINATION_COLUMN,
    ROUTE_NUMBER_COLUMN,
    ROUTES_DIRS,
    STOPS_DIRS,
    report_failure,
    report_success,
)

NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
STOPS_DIR = STOPS_DIRS["processed"]
ROUTES_DIR = ROUTES_DIRS["processed"]
OUTPUT_DIR = DB_DIRS["processed"]
YEARLY_STOPS_PATTERN = re.compile(r"Stops-With-Neighborhoods-(\d{4})\.csv")
YEARLY_ROUTES_PATTERN = re.compile(r"Routes-(\d{4})\.csv")

# Schema column -> source column.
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

# Neighborhood polygons are long WKT strings (up to ~72 KB).
csv.field_size_limit(2**31 - 1)


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Write the Neighborhood, BusStop and BusRoute tables to data/db/."
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=DB_SCHEMA_SQL,
        help="schema.sql to write against (default: contract/schema.sql)",
    )
    return parser.parse_args(args)


def project_rows(table, column_map, source_path):
    """Yield the table's rows from a source CSV, in schema column order."""
    check_mapping(table, column_map)
    float_columns = {c.name for c in table.columns if c.kind == "FLOAT"}
    with open(source_path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{Path(source_path).name} has no header row.")
        missing = [s for s in column_map.values() if s not in reader.fieldnames]
        if missing:
            raise ValueError(
                f"{Path(source_path).name} is missing columns: {missing}."
            )
        for record in reader:
            row = []
            for column in table.csv_columns:
                value = record[column_map[column]]
                if column in float_columns:
                    value = as_float_field(value)
                row.append(value)
            yield row


def yearly_files(directory, pattern):
    """Return [(year, path)] of a directory's per-year files, oldest first."""
    directory = Path(directory)
    if not directory.is_dir():
        return []
    found = []
    for path in directory.iterdir():
        match = pattern.fullmatch(path.name)
        if match and path.is_file():
            found.append((int(match.group(1)), path))
    return sorted(found)


def yearly_stops_files(stops_dir):
    """Return [(year, path)] of the processed per-year stops, oldest first."""
    return yearly_files(stops_dir, YEARLY_STOPS_PATTERN)


def yearly_routes_files(routes_dir):
    """Return [(year, path)] of the processed per-year routes, oldest first."""
    return yearly_files(routes_dir, YEARLY_ROUTES_PATTERN)


def union_yearly_rows(table, column_map, key_columns, files, existing_path, source):
    """Rows of every year's file, one per key, the newest year winning.

    Rows already in ``existing_path`` (with the current header) are kept.
    """
    if not files:
        raise FileNotFoundError(
            f"No {source}; run its exporter for at least one academic year."
        )
    keys = [table.csv_columns.index(column) for column in key_columns]
    rows = {}
    existing_path = Path(existing_path)
    if existing_path.is_file():
        with open(existing_path, "r", encoding="utf-8", newline="") as handle:
            header = next(csv.reader(handle), None)
        if header is not None and tuple(header) == table.csv_columns:
            for _line, row in read_table_rows(existing_path):
                rows[tuple(row[k] for k in keys)] = row
    for _year, path in files:  # oldest first, so newer years overwrite
        for row in project_rows(table, column_map, path):
            rows[tuple(row[k] for k in keys)] = row
    return [rows[key] for key in sorted(rows)], [year for year, _path in files]


def bus_stop_rows(table, stops_dir, existing_path):
    """BusStop rows: every year's stops, the newest year winning per stop."""
    return union_yearly_rows(
        table, BUS_STOP_COLUMN_MAP, ("StopNumber",), yearly_stops_files(stops_dir),
        existing_path, f"Stops-With-Neighborhoods-<Year>.csv in {stops_dir}",
    )


def bus_route_rows(table, routes_dir, existing_path):
    """BusRoute rows: every year's (route, destination) pairs."""
    return union_yearly_rows(
        table, BUS_ROUTE_COLUMN_MAP, ("RouteNumber", "RouteDestination"),
        yearly_routes_files(routes_dir), existing_path, f"Routes-<Year>.csv in {routes_dir}",
    )


def write_static_tables(
    schema_path=DB_SCHEMA_SQL,
    neighborhoods_csv=NEIGHBORHOODS_CSV,
    stops_dir=STOPS_DIR,
    output_dir=OUTPUT_DIR,
    routes_dir=ROUTES_DIR,
):
    """Write Neighborhood, BusStop and BusRoute.

    Return (row counts, years per table, {table: ForeignKeyFilter}).
    """
    tables = load_schema(schema_path)
    output_dir = Path(output_dir)
    neighborhoods_csv = Path(neighborhoods_csv)
    if not neighborhoods_csv.is_file():
        raise FileNotFoundError(f"Neighborhood source file not found: {neighborhoods_csv}.")

    neighborhood = tables["Neighborhood"]
    bus_stop = tables["BusStop"]
    bus_route = tables["BusRoute"]
    check_mapping(bus_stop, BUS_STOP_COLUMN_MAP)
    check_mapping(bus_route, BUS_ROUTE_COLUMN_MAP)
    bus_stop_path = output_dir / single_filename("BusStop")
    bus_route_path = output_dir / single_filename("BusRoute")
    stops, stop_years = bus_stop_rows(bus_stop, stops_dir, bus_stop_path)
    routes, route_years = bus_route_rows(bus_route, routes_dir, bus_route_path)
    sources = {
        "Neighborhood": project_rows(neighborhood, NEIGHBORHOOD_COLUMN_MAP, neighborhoods_csv),
        "BusStop": stops,
        "BusRoute": routes,
    }

    counts, filters = {}, {}
    for name in [n for n in tables if n in sources]:  # schema order: parents first
        filters[name] = foreign_key_filter(tables, name, output_dir)
        counts[name] = write_table_csv(
            output_dir / single_filename(name),
            tables[name].csv_columns,
            filters[name].filter(sources[name]),
        )
    return counts, {"stops": stop_years, "routes": route_years}, filters


def main(args=None):
    config = parse_args(args)
    try:
        counts, years, filters = write_static_tables(schema_path=config.schema)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure("Database Static Writer", error)
        sys.exit(1)

    dropped = "".join(
        f" {name}: dropped {f.describe()}." for name, f in filters.items() if f.dropped_rows
    )
    report_success(
        "Database Static Writer",
        ", ".join(f"{single_filename(t)} ({n} rows)" for t, n in counts.items())
        + f" were written successfully (stops of {', '.join(map(str, years['stops']))}; "
        + f"routes of {', '.join(map(str, years['routes']))}).{dropped}",
    )


if __name__ == "__main__":
    main()
