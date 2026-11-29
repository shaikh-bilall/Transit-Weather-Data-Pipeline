"""Write the Neighborhood and BusStop tables to data/db/."""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from db_contract import (
    as_float_field,
    check_mapping,
    load_schema,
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
STOPS_CSV = STOPS_DIRS["processed"] / "Stops-With-Neighborhoods.csv"
OUTPUT_DIR = DB_DIRS["processed"]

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


def write_static_tables(
    schema_path=DB_SCHEMA_SQL,
    neighborhoods_csv=NEIGHBORHOODS_CSV,
    stops_csv=STOPS_CSV,
    output_dir=OUTPUT_DIR,
):
    """Write Neighborhood.csv and BusStop.csv; return their row counts."""
    tables = load_schema(schema_path)
    output_dir = Path(output_dir)
    counts = {}
    for table_name, column_map, source in (
        ("Neighborhood", NEIGHBORHOOD_COLUMN_MAP, neighborhoods_csv),
        ("BusStop", BUS_STOP_COLUMN_MAP, stops_csv),
    ):
        source = Path(source)
        if not source.is_file():
            raise FileNotFoundError(f"{table_name} source file not found: {source}.")
        table = tables[table_name]
        counts[table_name] = write_table_csv(
            output_dir / single_filename(table_name),
            table.csv_columns,
            project_rows(table, column_map, source),
        )
    return counts


def main(args=None):
    config = parse_args(args)
    try:
        counts = write_static_tables(schema_path=config.schema)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure("Database Static Writer", error)
        sys.exit(1)

    report_success(
        "Database Static Writer",
        ", ".join(f"{single_filename(t)} ({n} rows)" for t, n in counts.items())
        + " were written successfully.",
    )


if __name__ == "__main__":
    main()
