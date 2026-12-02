"""Write one month of PassUp to data/db/.

Only pass-ups whose route label resolved to a single BusRoute destination are
loaded; the rest are counted. A loaded row that fails a foreign key (its hour,
route or neighborhood isn't in data/db/, or is empty, since every key column is
NOT NULL) is dropped: a pass-up outside every neighborhood never loads.
PassUpTime is the exact time of the pass-up and Time is its hour.
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from contract.foreign_keys import foreign_key_filter
from contract.schema import load_schema
from contract.table_files import shard_filename, write_table_csv
from contract.tables import check_mapping
from contract.values import as_float_field, hour_of, month_prefix, normalize_time
from dbwrite.source_rows import read_source_records, require_month
from utils.cli import calendar_month_parser
from utils.filenames import passup_resolved_filename
from utils.passup_routes import PASSUP_LOADED_RULES, PASSUP_RULE_COLUMN
from utils.paths import DB_DIRS, DB_SCHEMA_SQL, PASSUP_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Database Pass-up Writer"
INPUT_DIR = PASSUP_DIRS["processed"]
OUTPUT_DIR = DB_DIRS["processed"]

PASSUP_COLUMN_MAP = {
    "PassUpID": "Pass-Up ID",
    "PassUpType": "Pass-Up Type",
    "Date": "Date",
    "PassUpTime": "Time",
    "Time": "Time",
    "Longitude": "Longitude",
    "Latitude": "Latitude",
    "RouteNumber": "Route Number",
    "RouteDestination": "Route Destination",
    "NeighborhoodName": "Neighborhood Name",
}


def parse_args(args=None):
    parser = calendar_month_parser("Write one month of PassUp to data/db/.", schema=True)
    return parser.parse_args(args)


def input_filename(year, month):
    return passup_resolved_filename(year, month)


def passup_row(record, columns, prefix, location):
    event_date = record["Date"]
    require_month(location, "Date", event_date, prefix)
    try:
        event_time = normalize_time(record["Time"])
    except ValueError as error:
        raise ValueError(f"{location}: Time {error}") from error
    values = {column: record[source] for column, source in PASSUP_COLUMN_MAP.items()}
    values["Date"] = event_date
    values["PassUpTime"] = event_time
    values["Time"] = hour_of(event_time)
    values["Longitude"] = as_float_field(values["Longitude"])
    values["Latitude"] = as_float_field(values["Latitude"])
    return [values[column] for column in columns]


def iter_passups(input_path, columns, year, month, stats, fk_filter=None):
    """Yield the month's loadable rows; count the unresolved ones in ``stats``."""
    prefix = month_prefix(year, month)
    required = sorted({*PASSUP_COLUMN_MAP.values(), PASSUP_RULE_COLUMN})
    for location, record in read_source_records(input_path, required):
        if record[PASSUP_RULE_COLUMN] not in PASSUP_LOADED_RULES:
            stats["discarded"] += 1
            continue
        row = passup_row(record, columns, prefix, location)
        if fk_filter is None or fk_filter.keep(row):
            yield row


def write_passup_month(
    year, month, schema_path=DB_SCHEMA_SQL, input_dir=INPUT_DIR, output_dir=OUTPUT_DIR
):
    """Return (filename, rows written, unresolved rows, ForeignKeyFilter)."""
    tables = load_schema(schema_path)
    table = tables["PassUp"]
    check_mapping(table, PASSUP_COLUMN_MAP)
    fk_filter = foreign_key_filter(tables, table.name, output_dir, year, month)
    input_path = Path(input_dir) / input_filename(year, month)
    if not input_path.is_file():
        raise FileNotFoundError(f"Route-resolved pass-up file not found: {input_path}.")
    output_path = Path(output_dir) / shard_filename(table.name, year, month)
    stats = {"discarded": 0}
    count = write_table_csv(
        output_path,
        table.csv_columns,
        iter_passups(input_path, table.csv_columns, year, month, stats, fk_filter),
    )
    return output_path.name, count, stats["discarded"], fk_filter


def describe_result(filename, count, discarded, fk_filter, source_filename):
    note = ""
    if discarded:
        note += (
            f" {discarded} pass-up(s) with no single matching BusRoute destination were "
            f"discarded (see {source_filename})."
        )
    if fk_filter.dropped_rows:
        note += (
            f" {fk_filter.dropped_rows} pass-up(s) failing a foreign key were dropped: "
            f"{fk_filter.describe()}."
        )
    return f"{filename} ({count} rows) was written successfully.{note}"


def main(args=None):
    config = parse_args(args)
    try:
        filename, count, discarded, fk_filter = write_passup_month(
            config.year, config.month, schema_path=config.schema
        )
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    source = input_filename(config.year, config.month)
    report_success(OPERATION, describe_result(filename, count, discarded, fk_filter, source))


if __name__ == "__main__":
    main()
