"""Clean one calendar month out of the all-time pass-up snapshot.

The source's timestamp, in whichever format the source used, becomes an ISO date
and a 24-hour time; the WKT location becomes longitude and latitude; and pass-ups that can never be placed (no route, destination or
location, or a school charter route) are left out.
"""

import argparse
import csv
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.filenames import PASSUP_SNAPSHOT_GLOB, PASSUP_SNAPSHOT_PATTERN, passup_filename
from utils.paths import PASSUP_DIRS
from utils.reporting import report_failure, report_success
from utils.source_fields import is_school_route, replace_columns, split_point

OPERATION = "Pass-up Cleaner"
RAW_DIR = PASSUP_DIRS["raw"]
OUTPUT_DIR = PASSUP_DIRS["staging"]
TIME_COLUMN = "Time"
DATE_COLUMN = "Date"
ROUTE_NUMBER_COLUMN = "Route Number"
ROUTE_DESTINATION_COLUMN = "Route Destination"
LOCATION_COLUMN = "Location"
REQUIRED_COLUMNS = (TIME_COLUMN, ROUTE_NUMBER_COLUMN, ROUTE_DESTINATION_COLUMN, LOCATION_COLUMN)
TIMESTAMP_FORMATS = (
    "%m/%d/%Y %I:%M:%S %p",
    "%m/%d/%Y %I:%M %p",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M",
)


def parse_args(args=None):
    parser = argparse.ArgumentParser(description="Clean downloaded Transit Pass-Ups data for one month.")
    parser.add_argument("--year", type=int, required=True, help="Calendar year to extract (e.g., 2023)")
    parser.add_argument(
        "--month", type=int, choices=range(1, 13), required=True, help="Calendar month to extract (1-12)"
    )
    return parser.parse_args(args)


def find_input_file(raw_dir):
    """Return the newest dated snapshot, or None."""
    matches = []
    for path in Path(raw_dir).glob(PASSUP_SNAPSHOT_GLOB):
        match = re.fullmatch(PASSUP_SNAPSHOT_PATTERN, path.name)
        if match is None:
            continue
        try:
            matches.append((datetime.strptime(match.group(1), "%Y%m%d").date(), path))
        except ValueError:
            continue
    if not matches:
        return None
    return max(matches, key=lambda match: match[0])[1]


def record_timestamp(value):
    value = value.strip()
    for timestamp_format in TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(value, timestamp_format)
        except ValueError:
            continue
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError as error:
        raise RuntimeError(f"Invalid {TIME_COLUMN} value: {value!r}.") from error
    if len(value) <= len("YYYY-MM-DD"):
        raise RuntimeError(f"{TIME_COLUMN} value has no time of day: {value!r}.")
    return timestamp


def coordinates(value):
    """Return (longitude, latitude) as numbers."""
    try:
        longitude, latitude = split_point(value)
        return float(longitude), float(latitude)
    except ValueError as error:
        raise RuntimeError(f"Invalid {LOCATION_COLUMN} value: {value.strip()!r}.") from error


def output_filename(year, month):
    return passup_filename(year, month)


class RowCleaner:
    def __init__(self, header):
        normalized = [column.strip().lstrip("﻿") for column in header]
        for column in REQUIRED_COLUMNS:
            if column not in normalized:
                raise RuntimeError(f"Missing expected column: {column!r}.")
        self.width = len(header)
        self.time = normalized.index(TIME_COLUMN)
        self.route_number = normalized.index(ROUTE_NUMBER_COLUMN)
        self.route_destination = normalized.index(ROUTE_DESTINATION_COLUMN)
        self.location = normalized.index(LOCATION_COLUMN)

    def output_header(self, header):
        return replace_columns(header, {
            self.time: [DATE_COLUMN, TIME_COLUMN],
            self.location: ["Longitude", "Latitude"],
        })

    def is_placeable(self, row):
        return bool(
            row[self.route_number].strip()
            and row[self.route_destination].strip()
            and row[self.location].strip()
            and not is_school_route(row[self.route_number])
        )

    def clean(self, row, timestamp):
        return replace_columns(row, {
            self.time: [timestamp.strftime("%Y-%m-%d"), timestamp.strftime("%H:%M:%S")],
            self.location: coordinates(row[self.location]),
        })


def month_rows(reader, cleaner, year, month):
    for row_number, row in enumerate(reader, start=2):
        if len(row) != cleaner.width:
            raise RuntimeError(f"Row {row_number} has {len(row)} columns; expected {cleaner.width}.")
        if not cleaner.is_placeable(row):
            continue
        timestamp = record_timestamp(row[cleaner.time])
        if (timestamp.year, timestamp.month) == (year, month):
            yield cleaner.clean(row, timestamp)


def clean_passups(input_path, year, month, output_dir):
    """Write the month's file; return "created" or "replaced"."""
    input_path = Path(input_path) if input_path is not None else None
    output_dir = Path(output_dir)
    if input_path is None or not input_path.is_file():
        raise FileNotFoundError(f"Pass-up input file not found: {input_path}.")

    output_path = output_dir / output_filename(year, month)
    was_existing = output_path.exists()
    output_dir.mkdir(parents=True, exist_ok=True)

    with input_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as infile:
        reader = csv.reader(infile)
        header = next(reader, None)
        if not header:
            raise RuntimeError("The input CSV is empty or has no header row.")
        cleaner = RowCleaner(header)
        with output_path.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.writer(output_file, lineterminator="\n")
            writer.writerow(cleaner.output_header(header))
            writer.writerows(month_rows(reader, cleaner, year, month))

    return "replaced" if was_existing else "created"


def main(args=None):
    config = parse_args(args)
    try:
        input_path = find_input_file(RAW_DIR)
        if input_path is None:
            raise FileNotFoundError(f"No dated pass-up CSV found in {RAW_DIR}.")
        status = clean_passups(input_path, config.year, config.month, OUTPUT_DIR)
    except (OSError, RuntimeError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    output_path = OUTPUT_DIR / output_filename(config.year, config.month)
    report_success(OPERATION, f"{output_path.name} was {status} successfully.")


if __name__ == "__main__":
    main()
