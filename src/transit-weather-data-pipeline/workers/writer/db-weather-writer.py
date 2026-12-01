"""Write one month of TimeAndWeather to data/db/.

The weather station's own columns aren't part of the schema. Category is set by
the database's trigger. Weather values may be missing (NULL).
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from contract.schema import load_schema
from contract.table_files import shard_filename, write_table_csv
from contract.tables import check_mapping
from contract.values import as_float_field, month_prefix, normalize_time
from dbwrite.source_rows import read_source_records, require_month
from utils.cli import calendar_month_parser
from utils.filenames import merged_weather_filename
from utils.paths import DB_DIRS, DB_SCHEMA_SQL, WEATHER_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Database Weather Writer"
INPUT_DIR = WEATHER_DIRS["processed"]
OUTPUT_DIR = DB_DIRS["processed"]

WEATHER_COLUMN_MAP = {
    "Date": "Date",
    "Time": "Time (LST)",
    "Temperature": "Temperature (Celsius)",
    "SnowOnGround": "Snow On Ground (cm)",
    "WindChill": "Wind Chill",
    "Precipitation": "Precipitation (mm)",
}
FLOAT_COLUMNS = ("Temperature", "SnowOnGround", "WindChill", "Precipitation")


def parse_args(args=None):
    parser = calendar_month_parser("Write one month of TimeAndWeather to data/db/.", schema=True)
    return parser.parse_args(args)


def input_filename(year, month):
    return merged_weather_filename(year, month)


def weather_row(record, columns, prefix, location):
    values = {column: record[source] for column, source in WEATHER_COLUMN_MAP.items()}
    require_month(location, "Date", values["Date"], prefix)
    values["Time"] = normalize_time(values["Time"])
    for column in FLOAT_COLUMNS:
        values[column] = as_float_field(values[column])
    return [values[column] for column in columns]


def iter_weather(input_path, columns, year, month):
    prefix = month_prefix(year, month)
    for location, record in read_source_records(input_path, list(WEATHER_COLUMN_MAP.values())):
        yield weather_row(record, columns, prefix, location)


def write_weather_month(
    year, month, schema_path=DB_SCHEMA_SQL, input_dir=INPUT_DIR, output_dir=OUTPUT_DIR
):
    """Return (filename, rows written)."""
    table = load_schema(schema_path)["TimeAndWeather"]
    check_mapping(table, WEATHER_COLUMN_MAP)
    input_path = Path(input_dir) / input_filename(year, month)
    if not input_path.is_file():
        raise FileNotFoundError(f"Weather input file not found: {input_path}.")
    output_path = Path(output_dir) / shard_filename(table.name, year, month)
    count = write_table_csv(
        output_path, table.csv_columns, iter_weather(input_path, table.csv_columns, year, month)
    )
    return output_path.name, count


def main(args=None):
    config = parse_args(args)
    try:
        filename, count = write_weather_month(config.year, config.month, schema_path=config.schema)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, f"{filename} ({count} rows) was written successfully.")


if __name__ == "__main__":
    main()
