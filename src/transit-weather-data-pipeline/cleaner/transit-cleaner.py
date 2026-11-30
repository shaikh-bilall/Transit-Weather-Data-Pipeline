"""Clean one month of transit on-time performance data.

The scheduled timestamp becomes a date and a time, the WKT location becomes
longitude and latitude, and rows that can never match a BusRoute (no route, no
destination, or a school charter route) are left out.
"""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils.filenames import transit_filename
from utils.months import MONTH_FULL
from utils.paths import TRANSIT_DIRS
from utils.reporting import report_failure, report_success
from utils.source_fields import is_school_route, replace_columns, split_point, split_timestamp

OPERATION = "Transit Cleaner"
INPUT_DIR = TRANSIT_DIRS["staging"]
OUTPUT_DIR = TRANSIT_DIRS["processed"]

SCHEDULED_COL = "Scheduled Time"
LOCATION_COL = "Location"
ROUTE_NUMBER_COL = "Route Number"
ROUTE_DESTINATION_COL = "Route Destination"
CANDIDATE_DELIMITERS = [",", "\t", ";", "|"]
BUFFER_BYTES = 1024 * 1024


def parse_args(args=None):
    parser = argparse.ArgumentParser(description="Clean a monthly Transit CSV file.")
    parser.add_argument(
        "--input-filename", required=True, help="Input Transit CSV filename in data/staging/transit"
    )
    return parser.parse_args(args)


def parse_input_filename(input_filename):
    """Return (year, month) of an on_time_performance_yyyy_mm.csv filename."""
    parts = input_filename.replace(".csv", "").split("_")
    if len(parts) < 5:
        raise ValueError(
            f"Invalid input filename format: {input_filename!r}; expected "
            "on_time_performance_yyyy_mm.csv."
        )
    try:
        month = int(parts[4])
    except ValueError as error:
        raise ValueError(f"Invalid month number: {parts[4]!r}.") from error
    if month not in MONTH_FULL:
        raise ValueError(f"Invalid month number: {month}. Expected 1-12.")
    return parts[3], month


def find_header_and_delimiter(lines):
    """Consume lines up to and including the header; return (header, delimiter).

    FIXME: the source file can start with junk lines that make csv.Sniffer
    unreliable, so the header and its delimiter are found by trial parsing.
    """
    for raw_line in lines:
        for delimiter in CANDIDATE_DELIMITERS:
            try:
                row = next(csv.reader([raw_line], delimiter=delimiter, quotechar='"'))
            except csv.Error:
                continue
            normalized = [column.strip().lstrip("﻿") for column in row]
            if SCHEDULED_COL in normalized and LOCATION_COL in normalized:
                return normalized, delimiter
    raise RuntimeError(f"Could not find a header containing '{SCHEDULED_COL}' and '{LOCATION_COL}'.")


def split_scheduled_time(value):
    scheduled_date, scheduled_time = split_timestamp(value)
    if not scheduled_time:
        raise ValueError(f"Invalid Scheduled Time value: {value.strip()!r}")
    return scheduled_date, scheduled_time


class RowCleaner:
    def __init__(self, header):
        self.width = len(header)
        self.scheduled = header.index(SCHEDULED_COL)
        self.location = header.index(LOCATION_COL)
        self.route_number = header.index(ROUTE_NUMBER_COL)
        self.route_destination = header.index(ROUTE_DESTINATION_COL)

    def output_header(self, header):
        return replace_columns(header, {
            self.scheduled: ["Scheduled Date", "Scheduled Time"],
            self.location: ["Longitude", "Latitude"],
        })

    def is_loadable(self, row):
        route_number = row[self.route_number]
        return bool(
            route_number.strip()
            and row[self.route_destination].strip()
            and not is_school_route(route_number)
        )

    def clean(self, row):
        return replace_columns(row, {
            self.scheduled: split_scheduled_time(row[self.scheduled]),
            self.location: split_point(row[self.location]),
        })


def clean_rows(reader, cleaner):
    for row_number, row in enumerate(reader, start=2):
        if len(row) != cleaner.width:
            raise RuntimeError(f"Row {row_number} has {len(row)} columns; expected {cleaner.width}.")
        if cleaner.is_loadable(row):
            yield cleaner.clean(row)


def clean_file(input_file, output_file):
    with open(
        input_file, "r", encoding="utf-8-sig", errors="replace", newline="", buffering=BUFFER_BYTES
    ) as infile:
        header, delimiter = find_header_and_delimiter(infile)
        cleaner = RowCleaner(header)
        with open(output_file, "w", encoding="utf-8", newline="", buffering=BUFFER_BYTES) as outfile:
            writer = csv.writer(
                outfile, delimiter=delimiter, quotechar='"', quoting=csv.QUOTE_MINIMAL, lineterminator="\n"
            )
            writer.writerow(cleaner.output_header(header))
            reader = csv.reader(infile, delimiter=delimiter, quotechar='"')
            writer.writerows(clean_rows(reader, cleaner))


def main(args=None):
    config = parse_args(args)
    try:
        year, month = parse_input_filename(config.input_filename)
    except ValueError as error:
        report_failure(OPERATION, error)
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_file = OUTPUT_DIR / transit_filename(year, month)
    try:
        clean_file(INPUT_DIR / config.input_filename, output_file)
    except (OSError, RuntimeError, ValueError, IndexError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, f"{output_file.name} was cleaned successfully.")


if __name__ == "__main__":
    main()
