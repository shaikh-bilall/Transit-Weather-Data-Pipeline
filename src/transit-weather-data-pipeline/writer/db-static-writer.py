"""Write the Neighborhood and BusStop tables to data/db/.

BusStop is the union of every academic year's processed stops
(data/processed/stops/Stops-With-Neighborhoods-<Year>.csv). A stop listed by
several years' GTFS archives takes the newest year's row. Stops already in
data/db/BusStop.csv that no present year lists are kept, so adding a year
never drops another year's stops.
"""

import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from db_contract import (
    as_float_field,
    check_mapping,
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
    STOPS_DIRS,
    report_failure,
    report_success,
)

NEIGHBORHOODS_CSV = NEIGHBORHOOD_DIRS["processed"] / NEIGHBORHOOD_FILENAME
STOPS_DIR = STOPS_DIRS["processed"]
OUTPUT_DIR = DB_DIRS["processed"]
YEARLY_STOPS_PATTERN = re.compile(r"Stops-With-Neighborhoods-(\d{4})\.csv")

# Schema column -> source column.
NEIGHBORHOOD_COLUMN_MAP = {
    "Name": "Name",
    "NeighborhoodID": "ID",
    "Polygon": "Location",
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
        description="Write the Neighborhood and BusStop tables to data/db/."
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=DB_SCHEMA_SQL,
        help="schema.sql of Transit-Weather-DB-Interface (default: sibling project)",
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


def yearly_stops_files(stops_dir):
    """Return [(year, path)] of the processed per-year stops, oldest first."""
    stops_dir = Path(stops_dir)
    if not stops_dir.is_dir():
        return []
    found = []
    for path in stops_dir.iterdir():
        match = YEARLY_STOPS_PATTERN.fullmatch(path.name)
        if match and path.is_file():
            found.append((int(match.group(1)), path))
    return sorted(found)


def bus_stop_rows(table, stops_dir, existing_path):
    """BusStop rows: every year's stops, the newest year winning per stop."""
    key = table.csv_columns.index("StopNumber")
    rows = {}
    existing_path = Path(existing_path)
    if existing_path.is_file():
        with open(existing_path, "r", encoding="utf-8", newline="") as handle:
            header = next(csv.reader(handle), None)
        if header is not None and tuple(header) == table.csv_columns:
            for _line, row in read_table_rows(existing_path):
                rows[row[key]] = row
    files = yearly_stops_files(stops_dir)
    if not files:
        raise FileNotFoundError(
            f"No Stops-With-Neighborhoods-<Year>.csv in {stops_dir}; "
            "run the stops exporter for at least one academic year."
        )
    for _year, path in files:  # oldest first, so newer years overwrite
        for row in project_rows(table, BUS_STOP_COLUMN_MAP, path):
            rows[row[key]] = row
    return [rows[stop] for stop in sorted(rows)], [year for year, _path in files]


def write_static_tables(
    schema_path=DB_SCHEMA_SQL,
    neighborhoods_csv=NEIGHBORHOODS_CSV,
    stops_dir=STOPS_DIR,
    output_dir=OUTPUT_DIR,
):
    """Write Neighborhood.csv and BusStop.csv; return (row counts, stop years)."""
    tables = load_schema(schema_path)
    output_dir = Path(output_dir)
    neighborhoods_csv = Path(neighborhoods_csv)
    if not neighborhoods_csv.is_file():
        raise FileNotFoundError(f"Neighborhood source file not found: {neighborhoods_csv}.")

    counts = {}
    neighborhood = tables["Neighborhood"]
    counts["Neighborhood"] = write_table_csv(
        output_dir / single_filename("Neighborhood"),
        neighborhood.csv_columns,
        project_rows(neighborhood, NEIGHBORHOOD_COLUMN_MAP, neighborhoods_csv),
    )

    bus_stop = tables["BusStop"]
    check_mapping(bus_stop, BUS_STOP_COLUMN_MAP)
    bus_stop_path = output_dir / single_filename("BusStop")
    rows, years = bus_stop_rows(bus_stop, stops_dir, bus_stop_path)
    counts["BusStop"] = write_table_csv(bus_stop_path, bus_stop.csv_columns, rows)
    return counts, years


def main(args=None):
    config = parse_args(args)
    try:
        counts, years = write_static_tables(schema_path=config.schema)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure("Database Static Writer", error)
        sys.exit(1)

    report_success(
        "Database Static Writer",
        ", ".join(f"{single_filename(t)} ({n} rows)" for t, n in counts.items())
        + f" were written successfully (stops of {', '.join(map(str, years))}).",
    )


if __name__ == "__main__":
    main()
