"""Write one month of PassUp to data/db/PassUp-YYYY-MM.csv.

Reads the route-resolved pass-ups written by passup-route-normalizer.py and
loads the rows whose label matched a BusRoute destination of their route, and
the rows with no route at all. The rest (no match, several matches, a route not
in BusRoute) are discarded and counted. The loaded rows are then checked against
every foreign key of schema.sql (db_contract.ForeignKeyFilter): a row whose hour
isn't in the month's data/db/TimeAndWeather shard, or whose route or
neighborhood isn't in BusRoute or Neighborhood, is dropped. Dates become ISO (YYYY-MM-DD), times
become 24-hour HH:MM:SS, and Time is the hour of PassUpTime. The original route
label stays in the processed file only.
"""

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils import load_db_contract

load_db_contract()  # registers contract/db-contract.py as db_contract

from db_contract import (
    as_float_field,
    check_mapping,
    foreign_key_filter,
    hour_of,
    load_schema,
    shard_filename,
    write_table_csv,
)
from utils import (
    DB_DIRS,
    DB_SCHEMA_SQL,
    MONTH_ABBR,
    PASSUP_DIRS,
    PASSUP_LOADED_RULES,
    PASSUP_RULE_COLUMN,
    report_failure,
    report_success,
)

INPUT_DIR = PASSUP_DIRS["processed"]
OUTPUT_DIR = DB_DIRS["processed"]

# Schema column -> source column (PassUpTime and Time both come from Time).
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

# The formats the pass-up cleaner can emit (it splits the source timestamp).
DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d")
TIME_FORMATS = ("%I:%M:%S %p", "%I:%M %p", "%H:%M:%S", "%H:%M")


def parse_args(args=None):
    parser = argparse.ArgumentParser(description="Write one month of PassUp to data/db/.")
    parser.add_argument("--year", type=int, required=True, help="Calendar year")
    parser.add_argument(
        "--month", type=int, choices=range(1, 13), required=True, help="Calendar month"
    )
    parser.add_argument("--schema", type=Path, default=DB_SCHEMA_SQL)
    return parser.parse_args(args)


def input_filename(year, month):
    return f"PassUp-{MONTH_ABBR[month]}-{year}-Route-Resolved.csv"


def _parse(value, formats, label):
    value = value.strip()
    for value_format in formats:
        try:
            return datetime.strptime(value, value_format)
        except ValueError:
            continue
    raise ValueError(f"{label} {value!r} is not in a known pass-up format.")


def to_iso_date(value):
    return _parse(value, DATE_FORMATS, "Date").strftime("%Y-%m-%d")


def to_24_hour(value):
    return _parse(value, TIME_FORMATS, "Time").strftime("%H:%M:%S")


def iter_passups(input_path, columns, year, month, stats, fk_filter=None):
    """Yield the month's loadable PassUp rows; count the discarded ones in ``stats``."""
    month_prefix = f"{year:04d}-{month:02d}-"
    with open(input_path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{Path(input_path).name} has no header row.")
        missing = sorted(
            {
                s
                for s in (*PASSUP_COLUMN_MAP.values(), PASSUP_RULE_COLUMN)
                if s not in reader.fieldnames
            }
        )
        if missing:
            raise ValueError(f"{Path(input_path).name} is missing columns: {missing}.")
        for record in reader:
            where = f"{Path(input_path).name} line {reader.line_num}"
            if record[PASSUP_RULE_COLUMN] not in PASSUP_LOADED_RULES:
                stats["discarded"] += 1
                continue
            try:
                event_date = to_iso_date(record["Date"])
                event_time = to_24_hour(record["Time"])
            except ValueError as error:
                raise ValueError(f"{where}: {error}") from error
            if not event_date.startswith(month_prefix):
                raise ValueError(f"{where}: Date {event_date} is not in {month_prefix[:-1]}.")
            values = {c: record[s] for c, s in PASSUP_COLUMN_MAP.items()}
            values["Date"] = event_date
            values["PassUpTime"] = event_time
            values["Time"] = hour_of(event_time)
            values["Longitude"] = as_float_field(values["Longitude"])
            values["Latitude"] = as_float_field(values["Latitude"])
            row = [values[c] for c in columns]
            if fk_filter is None or fk_filter.keep(row):
                yield row


def write_passup_month(
    year, month, schema_path=DB_SCHEMA_SQL, input_dir=INPUT_DIR, output_dir=OUTPUT_DIR
):
    """Write one month's shard.

    Return (filename, rows written, rows discarded, ForeignKeyFilter): the
    discarded rows have no single BusRoute destination; the filter counts the
    rows dropped for failing a foreign key.
    """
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


def main(args=None):
    config = parse_args(args)
    try:
        filename, count, discarded, fk_filter = write_passup_month(
            config.year, config.month, schema_path=config.schema
        )
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure("Database Pass-up Writer", error)
        sys.exit(1)

    note = (
        f" {discarded} pass-up(s) with no single matching BusRoute destination were "
        f"discarded (see {input_filename(config.year, config.month)})."
        if discarded
        else ""
    )
    if fk_filter.dropped_rows:
        note += f" {fk_filter.dropped_rows} pass-up(s) failing a foreign key were dropped: {fk_filter.describe()}."
    report_success(
        "Database Pass-up Writer",
        f"{filename} ({count} rows) was written successfully.{note}",
    )


if __name__ == "__main__":
    main()
