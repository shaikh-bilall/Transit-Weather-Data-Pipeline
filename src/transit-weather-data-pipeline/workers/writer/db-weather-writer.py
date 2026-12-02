"""Write one month of TimeAndWeather to data/db/.

The weather station's own columns aren't part of the schema. Category is set by
the database's trigger. No weather value is left empty:

* SnowOnGround: an empty value is 0 cm.
* WindChill: an empty value is the hour's Temperature (calm wind).
* An hour with no Temperature, Precipitation or WindChill takes each from the
  same hour on the day before (itself filled, if it was empty) and the day after:
  the average of the two, or the one that has a value. Over several missing days
  the last known value is carried forward, and the last missing day averages it
  with the day after. At a month's edge the neighboring month's file is read.
"""

import csv
import sys
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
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
NO_SNOW = "0.0"
FILLED_COLUMNS = ("Temperature", "Precipitation", "WindChill")


def parse_args(args=None):
    parser = calendar_month_parser("Write one month of TimeAndWeather to data/db/.", schema=True)
    return parser.parse_args(args)


def input_filename(year, month):
    return merged_weather_filename(year, month)


def weather_hour(record, prefix, location):
    """Return the hour's {column: value}, with Time and the weather values normalized."""
    values = {column: record[source] for column, source in WEATHER_COLUMN_MAP.items()}
    require_month(location, "Date", values["Date"], prefix)
    values["Time"] = normalize_time(values["Time"])
    for column in FLOAT_COLUMNS:
        values[column] = as_float_field(values[column])
    return values


def read_month_hours(input_path, year, month):
    prefix = month_prefix(year, month)
    return [
        weather_hour(record, prefix, location)
        for location, record in read_source_records(input_path, list(WEATHER_COLUMN_MAP.values()))
    ]


class HourLookup:
    """The source hours by (Date, Time), reading a neighboring month's file when first needed."""

    def __init__(self, input_dir, year, month, hours):
        self.input_dir = Path(input_dir)
        self.read_months = {(year, month)}
        self.hours = {}
        self._add(hours)

    def _add(self, hours):
        for hour in hours:
            self.hours[(hour["Date"], hour["Time"])] = hour

    def get(self, day: date, time: str):
        month = (day.year, day.month)
        if month not in self.read_months:
            self.read_months.add(month)
            path = self.input_dir / input_filename(*month)
            if path.is_file():
                self._add(read_month_hours(path, *month))
        return self.hours.get((day.isoformat(), time))


def own_value(hour, column):
    """The hour's own value; an empty WindChill is the hour's Temperature (calm wind)."""
    if column == "WindChill":
        return hour["WindChill"] or hour["Temperature"]
    return hour[column]


class GapFiller:
    """Each hour's value, or the substitute for an hour that has none."""

    def __init__(self, lookup):
        self.lookup = lookup
        self.substitutes = {}

    def value(self, day: date, time: str, column: str) -> str:
        """Return the value, or "" when the hour isn't in the source data at all."""
        hour = self.lookup.get(day, time)
        if hour is None:
            return ""
        own = own_value(hour, column)
        if own != "":
            return own
        key = (column, day, time)
        if key not in self.substitutes:
            self.substitutes[key] = self._substitute(day, time, column)
        return self.substitutes[key]

    def _substitute(self, day, time, column):
        before = self.value(day - timedelta(days=1), time, column)
        after_hour = self.lookup.get(day + timedelta(days=1), time)
        after = own_value(after_hour, column) if after_hour is not None else ""
        found = [value for value in (before, after) if value != ""]
        if not found:
            raise ValueError(
                f"{column} of {day.isoformat()} {time} is empty, and the same hour has no "
                "value the day before or the day after: there is nothing to fill it with."
            )
        if len(found) == 1:
            return found[0]
        try:
            total = sum(Decimal(value) for value in found)
        except InvalidOperation as error:
            raise ValueError(
                f"{column} next to {day.isoformat()} {time} is not a number: {found}."
            ) from error
        return format(total / 2, "f")


def filled_hour(hour, filler):
    """Return the hour with every empty weather value substituted."""
    filled = dict(hour)
    if hour["SnowOnGround"] == "":
        filled["SnowOnGround"] = NO_SNOW
    day = date.fromisoformat(hour["Date"])
    for column in FILLED_COLUMNS:
        filled[column] = filler.value(day, hour["Time"], column)
    return filled


def iter_weather(input_path, columns, year, month, input_dir):
    hours = read_month_hours(input_path, year, month)
    filler = GapFiller(HourLookup(input_dir, year, month, hours))
    for hour in hours:
        filled = filled_hour(hour, filler)
        yield [filled[column] for column in columns]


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
        output_path, table.csv_columns, iter_weather(input_path, table.csv_columns, year, month, input_dir)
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
