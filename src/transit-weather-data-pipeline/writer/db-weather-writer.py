"""Write one month of TimeAndWeather to data/db/TimeAndWeather-YYYY-MM.csv.

The station columns aren't in the schema and are dropped. Category is set by the
database's trigger, so it isn't written. Weather values may be empty (NULL).
"""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils import load_db_contract

load_db_contract()  # registers contract/db-contract.py as db_contract

from db_contract import (
    as_float_field,
    check_mapping,
    load_schema,
    normalize_time,
    shard_filename,
    write_table_csv,
)
from utils import (
    DB_DIRS,
    DB_SCHEMA_SQL,
    MONTH_ABBR,
    WEATHER_DIRS,
    report_failure,
    report_success,
)

INPUT_DIR = WEATHER_DIRS["processed"]
OUTPUT_DIR = DB_DIRS["processed"]

# Schema column -> source column.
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
    parser = argparse.ArgumentParser(
        description="Write one month of TimeAndWeather to data/db/."
    )
    parser.add_argument("--year", type=int, required=True, help="Calendar year")
    parser.add_argument(
        "--month", type=int, choices=range(1, 13), required=True, help="Calendar month"
    )
    parser.add_argument("--schema", type=Path, default=DB_SCHEMA_SQL)
    return parser.parse_args(args)


def input_filename(year, month):
    return f"Hourly-Weather-{MONTH_ABBR[month]}-{year}-With-Snow.csv"


def iter_weather(input_path, columns, year, month):
    month_prefix = f"{year:04d}-{month:02d}-"
    with open(input_path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{Path(input_path).name} has no header row.")
        missing = [s for s in WEATHER_COLUMN_MAP.values() if s not in reader.fieldnames]
        if missing:
            raise ValueError(f"{Path(input_path).name} is missing columns: {missing}.")
        for record in reader:
            values = {c: record[s] for c, s in WEATHER_COLUMN_MAP.items()}
            if not values["Date"].startswith(month_prefix):
                raise ValueError(
                    f"{Path(input_path).name} line {reader.line_num}: Date "
                    f"{values['Date']!r} is not a YYYY-MM-DD date in {month_prefix[:-1]}."
                )
            values["Time"] = normalize_time(values["Time"])
            for column in FLOAT_COLUMNS:
                values[column] = as_float_field(values[column])
            yield [values[c] for c in columns]


def write_weather_month(
    year, month, schema_path=DB_SCHEMA_SQL, input_dir=INPUT_DIR, output_dir=OUTPUT_DIR
):
    """Write one month's shard; return (filename, rows)."""
    table = load_schema(schema_path)["TimeAndWeather"]
    check_mapping(table, WEATHER_COLUMN_MAP)
    input_path = Path(input_dir) / input_filename(year, month)
    if not input_path.is_file():
        raise FileNotFoundError(f"Weather input file not found: {input_path}.")
    output_path = Path(output_dir) / shard_filename(table.name, year, month)
    count = write_table_csv(
        output_path,
        table.csv_columns,
        iter_weather(input_path, table.csv_columns, year, month),
    )
    return output_path.name, count


def main(args=None):
    config = parse_args(args)
    try:
        filename, count = write_weather_month(
            config.year, config.month, schema_path=config.schema
        )
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure("Database Weather Writer", error)
        sys.exit(1)

    report_success(
        "Database Weather Writer", f"{filename} ({count} rows) was written successfully."
    )


if __name__ == "__main__":
    main()
