"""Clean downloaded pass-up records for one calendar month."""

import argparse
import csv
import re
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils import MONTH_ABBR, PASSUP_DIRS, is_school_route


RAW_DIR = PASSUP_DIRS["raw"]
OUTPUT_DIR = PASSUP_DIRS["staging"]
TIME_COLUMN = "Time"
DATE_COLUMN = "Date"
ROUTE_NUMBER_COLUMN = "Route Number"
ROUTE_DESTINATION_COLUMN = "Route Destination"
LOCATION_COLUMN = "Location"
FILENAME_PATTERN = re.compile(r"Transit_Pass-ups_(\d{8})\.csv")


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Clean downloaded Transit Pass-Ups data for one month."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Calendar year to extract (e.g., 2023)",
    )
    parser.add_argument(
        "--month",
        type=int,
        choices=range(1, 13),
        required=True,
        help="Calendar month to extract (1-12)",
    )
    return parser.parse_args(args)


def find_input_file(raw_dir):
    """Return the newest valid dated pass-up download, if one exists."""
    matches = []
    for path in Path(raw_dir).glob("Transit_Pass-ups_*.csv"):
        match = FILENAME_PATTERN.fullmatch(path.name)
        if match is None:
            continue
        try:
            download_date = datetime.strptime(match.group(1), "%Y%m%d").date()
        except ValueError:
            continue
        matches.append((download_date, path))

    if not matches:
        return None
    return max(matches, key=lambda match: match[0])[1]


def _record_year(value):
    """Return the calendar year in one of the source timestamp formats."""
    return _record_date(value).year


def _record_date(value):
    value = value.strip()
    for timestamp_format in (
        "%m/%d/%Y %I:%M:%S %p",
        "%m/%d/%Y %I:%M %p",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
    ):
        try:
            return datetime.strptime(value, timestamp_format)
        except ValueError:
            continue

    try:
        return date.fromisoformat(value[:10])
    except ValueError as error:
        raise RuntimeError(
            f"Invalid {TIME_COLUMN} value: {value!r}."
        ) from error


def _split_timestamp(value):
    """Return the date and time portions of a source timestamp."""
    value = value.strip()
    if "T" in value:
        return value.split("T", 1)

    parts = value.split(None, 1)
    if len(parts) == 2:
        return parts
    return value, ""


def split_point(value):
    """Convert a WKT POINT value into numeric longitude and latitude."""
    value = value.strip()
    open_paren = value.find("(")
    close_paren = value.rfind(")")
    if open_paren == -1 or close_paren <= open_paren:
        raise RuntimeError(f"Invalid {LOCATION_COLUMN} value: {value!r}.")

    coordinates = value[open_paren + 1:close_paren].split()
    if len(coordinates) != 2:
        raise RuntimeError(f"Invalid {LOCATION_COLUMN} coordinates: {value!r}.")

    try:
        longitude, latitude = (float(coordinate) for coordinate in coordinates)
    except ValueError as error:
        raise RuntimeError(
            f"Invalid {LOCATION_COLUMN} coordinates: {value!r}."
        ) from error

    return longitude, latitude


def output_filename(year, month):
    """Return the staged filename for one calendar month."""
    return f"PassUp-{MONTH_ABBR[month]}-{year}.csv"


def clean_passups(input_path, year, month, output_dir):
    """Write one month of pass-ups, replacing Location with coordinates."""
    input_path = Path(input_path) if input_path is not None else None
    output_dir = Path(output_dir)
    if input_path is None or not input_path.is_file():
        raise FileNotFoundError(f"Pass-up input file not found: {input_path}.")

    output_path = output_dir / output_filename(year, month)
    was_existing = output_path.exists()
    output_dir.mkdir(parents=True, exist_ok=True)

    with input_path.open(
        "r", encoding="utf-8-sig", errors="replace", newline=""
    ) as infile:
        reader = csv.reader(infile)
        header = next(reader, None)
        if not header:
            raise RuntimeError("The input CSV is empty or has no header row.")

        normalized_header = [column.strip().lstrip("\ufeff") for column in header]
        for column in (
            TIME_COLUMN,
            ROUTE_NUMBER_COLUMN,
            ROUTE_DESTINATION_COLUMN,
            LOCATION_COLUMN,
        ):
            if column not in normalized_header:
                raise RuntimeError(f"Missing expected column: {column!r}.")
        time_index = normalized_header.index(TIME_COLUMN)
        route_number_index = normalized_header.index(ROUTE_NUMBER_COLUMN)
        route_destination_index = normalized_header.index(ROUTE_DESTINATION_COLUMN)
        location_index = normalized_header.index(LOCATION_COLUMN)

        output_header = []
        for index, column in enumerate(header):
            if index == time_index:
                output_header.extend([DATE_COLUMN, TIME_COLUMN])
            elif index == location_index:
                output_header.extend(["Longitude", "Latitude"])
            else:
                output_header.append(column)

        with output_path.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.writer(output_file, lineterminator="\n")
            writer.writerow(output_header)

            for row_number, row in enumerate(reader, start=2):
                if len(row) != len(header):
                    raise RuntimeError(
                        f"Row {row_number} has {len(row)} columns; "
                        f"expected {len(header)}."
                    )
                if (
                    not row[route_number_index].strip()
                    or not row[route_destination_index].strip()
                    or not row[location_index].strip()
                    or is_school_route(row[route_number_index])
                ):
                    continue
                record_date = _record_date(row[time_index])
                if record_date.year == year and record_date.month == month:
                    longitude, latitude = split_point(row[location_index])
                    output_row = []
                    for index, value in enumerate(row):
                        if index == time_index:
                            output_row.extend(_split_timestamp(value))
                        elif index == location_index:
                            output_row.extend([longitude, latitude])
                        else:
                            output_row.append(value)
                    writer.writerow(output_row)

    return "replaced" if was_existing else "created"


def main(args=None):
    config = parse_args(args)

    try:
        input_path = find_input_file(RAW_DIR)
        if input_path is None:
            raise FileNotFoundError(
                f"No dated pass-up CSV found in {RAW_DIR}."
            )
        status = clean_passups(input_path, config.year, config.month, OUTPUT_DIR)
    except (OSError, RuntimeError) as error:
        message = " ".join(str(error).splitlines())
        print(f"Pass-up Cleaner Failure: {message}")
        sys.exit(1)

    output_path = OUTPUT_DIR / output_filename(config.year, config.month)
    print(
        f"Pass-up Cleaner Success: {output_path.name} was {status} successfully."
    )


if __name__ == "__main__":
    main()