"""Split the downloaded all-time pass-up CSV into yearly files."""

import argparse
import csv
import re
import sys
from datetime import date, datetime
from pathlib import Path


RAW_DIR = Path(__file__).resolve().parents[3] / "data" / "raw" / "passup"
OUTPUT_DIR = (
    Path(__file__).resolve().parents[3] / "data" / "staging" / "passup"
)
TIME_COLUMN = "Time"
ROUTE_NUMBER_COLUMN = "Route Number"
ROUTE_DESTINATION_COLUMN = "Route Destination"
LOCATION_COLUMN = "Location"
FILENAME_PATTERN = re.compile(r"Transit_Pass-ups_(\d{8})\.csv")
YEAR_PATTERN = re.compile(r"(\d{4})(?:-(\d{4}))?")


def parse_years(value):
    """Parse one calendar year or an inclusive YYYY-YYYY range."""
    match = YEAR_PATTERN.fullmatch(value.strip())
    if match is None:
        raise argparse.ArgumentTypeError(
            "Use a year (YYYY) or an inclusive year range (YYYY-YYYY)."
        )

    start_year = int(match.group(1))
    end_year = int(match.group(2) or start_year)
    if start_year < 1 or end_year > 9999:
        raise argparse.ArgumentTypeError("Years must be between 0001 and 9999.")
    if start_year > end_year:
        raise argparse.ArgumentTypeError("The start year must not exceed the end year.")

    return list(range(start_year, end_year + 1))


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Split downloaded Transit Pass-Ups data into yearly CSV files."
    )
    parser.add_argument(
        "--year",
        type=parse_years,
        required=True,
        help="Year or inclusive range of years to extract (e.g., 2023 or 2020-2023)",
    )
    config = parser.parse_args(args)
    config.years = config.year
    return config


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
    value = value.strip()
    try:
        return datetime.strptime(value, "%m/%d/%Y %I:%M:%S %p").year
    except ValueError:
        try:
            return date.fromisoformat(value[:10]).year
        except ValueError as error:
            raise RuntimeError(
                f"Invalid {TIME_COLUMN} value: {value!r}."
            ) from error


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


def clean_passups(input_path, years, output_dir):
    """Write requested years, replacing Location with numeric coordinates."""
    input_path = Path(input_path) if input_path is not None else None
    output_dir = Path(output_dir)
    requested_years = list(dict.fromkeys(years))
    results = {}
    pending_years = []

    for year in requested_years:
        if (output_dir / f"PassUp-{year:04d}.csv").exists():
            results[year] = "skipped"
        else:
            pending_years.append(year)

    if not pending_years:
        return results
    if input_path is None:
        raise FileNotFoundError("No downloaded pass-up CSV was found.")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_files = {}

    try:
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
            route_destination_index = normalized_header.index(
                ROUTE_DESTINATION_COLUMN
            )
            location_index = normalized_header.index(LOCATION_COLUMN)

            output_header = []
            for index, column in enumerate(header):
                if index == location_index:
                    output_header.extend(["Longitude", "Latitude"])
                else:
                    output_header.append(column)

            writers = {}
            for year in pending_years:
                output_path = output_dir / f"PassUp-{year:04d}.csv"
                output_file = output_path.open("w", encoding="utf-8", newline="")
                output_files[year] = output_file
                writer = csv.writer(output_file, lineterminator="\n")
                writer.writerow(output_header)
                writers[year] = writer
                results[year] = "created"

            for row_number, row in enumerate(reader, start=2):
                if len(row) != len(header):
                    raise RuntimeError(
                        f"Row {row_number} has {len(row)} columns; "
                        f"expected {len(header)}."
                    )
                if (
                    not row[route_number_index].strip()
                    or not row[route_destination_index].strip()
                ):
                    continue
                year = _record_year(row[time_index])
                if year in writers:
                    longitude, latitude = split_point(row[location_index])
                    output_row = []
                    for index, value in enumerate(row):
                        if index == location_index:
                            output_row.extend([longitude, latitude])
                        else:
                            output_row.append(value)
                    writers[year].writerow(output_row)
    finally:
        for output_file in output_files.values():
            output_file.close()

    return results


def main(args=None):
    config = parse_args(args)
    print("-" * 50)
    print("Pass-up Cleaner")
    print("-" * 50)

    try:
        if all(
            (OUTPUT_DIR / f"PassUp-{year:04d}.csv").exists()
            for year in config.years
        ):
            results = clean_passups(None, config.years, OUTPUT_DIR)
            input_path = None
        else:
            input_path = find_input_file(RAW_DIR)
            if input_path is None:
                raise FileNotFoundError(
                    f"No dated pass-up CSV found in {RAW_DIR}."
                )
            results = clean_passups(input_path, config.years, OUTPUT_DIR)
    except (OSError, RuntimeError) as error:
        print(f"  Error:  {error}")
        print("-" * 50)
        sys.exit(1)

    if input_path is not None:
        print(f"  Input:  {input_path}")
    for year, status in results.items():
        print(f"  {year}: {status} — {OUTPUT_DIR / f'PassUp-{year:04d}.csv'}")
    print("-" * 50)


if __name__ == "__main__":
    main()