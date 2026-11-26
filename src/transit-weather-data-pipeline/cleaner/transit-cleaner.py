import argparse
import csv
import sys
from pathlib import Path

# Ensure the parent package is importable when running the script directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import MONTH_FULL


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Clean a monthly Transit CSV file."
    )
    parser.add_argument(
        "--input-filename",
        required=True,
        help="Input Transit CSV filename in data/staging/transit",
    )
    return parser.parse_args(args)


# Directory globals
INPUT_DIR = Path("data/staging/transit")
OUTPUT_DIR = Path("data/processed/transit")

# Names used to find the real header row.
SCHEDULED_COL = "Scheduled Time"
LOCATION_COL = "Location"


def find_header_and_delimiter(f):
    """
    Scan the beginning of the file until we find a row containing
    both required column names.

    Returns:
        header_row, delimiter

    The file pointer is left immediately after the header row.
    """
    candidate_delimiters = [",", "\t", ";", "|"]

    for raw_line in f:
        # Try each likely delimiter because the garbage before the
        # actual header may make csv.Sniffer unreliable.
        for delimiter in candidate_delimiters:
            try:
                row = next(csv.reader(
                    [raw_line],
                    delimiter=delimiter,
                    quotechar='"'
                ))
            except csv.Error:
                continue

            normalized = [col.strip().lstrip("\ufeff") for col in row]

            if SCHEDULED_COL in normalized and LOCATION_COL in normalized:
                return normalized, delimiter

    raise RuntimeError(
        f"Could not find a header containing "
        f"'{SCHEDULED_COL}' and '{LOCATION_COL}'."
    )


def split_scheduled_time(value):
    """
    Handles both:

        01/07/2023 00:00
        2024-12-02T07:02:06

    Returns:
        date, time
    """
    value = value.strip()

    # ISO-style timestamp: 2024-12-02T07:02:06
    if "T" in value:
        date, time = value.split("T", 1)
        return date, time

    # Space / other whitespace separator:
    # 01/07/2023 00:00
    parts = value.split(None, 1)

    if len(parts) == 2:
        return parts[0], parts[1]

    raise ValueError(f"Invalid Scheduled Time value: {value!r}")


def split_point(value):
    """
    Converts:
        POINT (-97.1459288410626 49.887042889832)

    into:
        -97.1459288410626
        49.887042889832

    No regex is used.
    """
    value = value.strip()

    open_paren = value.find("(")
    close_paren = value.rfind(")")

    if open_paren == -1 or close_paren == -1 or close_paren <= open_paren:
        raise ValueError(f"Invalid POINT value: {value!r}")

    coords = value[open_paren + 1:close_paren].strip()

    parts = coords.split(None, 1)

    if len(parts) != 2:
        raise ValueError(f"Invalid POINT coordinates: {value!r}")

    longitude = parts[0]
    latitude = parts[1]

    return longitude, latitude


def main(args=None):
    config = parse_args(args)
    input_filename = config.input_filename

    # Extract year and month from the input filename (on_time_performance_yyyy_mm.csv)
    parts = input_filename.replace(".csv", "").split("_")
    if len(parts) < 5:
        print(f"{'─' * 50}")
        print(f"Transit Cleaner")
        print(f"{'─' * 50}")
        print(f"  Error:   Invalid input filename format: {input_filename!r}")
        print(f"  Expected: on_time_performance_yyyy_mm.csv")
        print(f"{'─' * 50}")
        sys.exit(1)
    year = parts[3]
    month_num = int(parts[4])
    if month_num not in MONTH_FULL:
        print(f"{'─' * 50}")
        print(f"Transit Cleaner")
        print(f"{'─' * 50}")
        print(f"  Error:   Invalid month number: {month_num}. Expected 1–12.")
        print(f"{'─' * 50}")
        sys.exit(1)
    month_name = MONTH_FULL[month_num]

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    input_file = INPUT_DIR / input_filename
    output_file = OUTPUT_DIR / f"Transit-{month_name}-{year}.csv"

    try:
        with open(
            input_file,
            "r",
            encoding="utf-8-sig",
            errors="replace",
            newline="",
            buffering=1024 * 1024,
        ) as infile:

            # Find the real header and consume everything before it.
            header, delimiter = find_header_and_delimiter(infile)

            scheduled_idx = header.index(SCHEDULED_COL)
            location_idx = header.index(LOCATION_COL)

            # Build the replacement header.
            # The original columns are removed and replaced in the same position.
            output_header = []

            for i, col in enumerate(header):
                if i == scheduled_idx:
                    output_header.extend(["Scheduled Date", "Scheduled Time"])
                elif i == location_idx:
                    output_header.extend(["Longitude", "Latitude"])
                else:
                    output_header.append(col)

            with open(
                output_file,
                "w",
                encoding="utf-8",
                newline="",
                buffering=1024 * 1024,
            ) as outfile:

                writer = csv.writer(
                    outfile,
                    delimiter=delimiter,
                    quotechar='"',
                    quoting=csv.QUOTE_MINIMAL,
                    lineterminator="\n",
                )

                writer.writerow(output_header)

                # Read one CSV record at a time.
                reader = csv.reader(
                    infile,
                    delimiter=delimiter,
                    quotechar='"'
                )

                row_number = 1

                for row in reader:
                    row_number += 1

                    if len(row) != len(header):
                        raise RuntimeError(
                            f"Row {row_number} has {len(row)} columns; "
                            f"expected {len(header)}."
                        )

                    scheduled_date, scheduled_clock = split_scheduled_time(
                        row[scheduled_idx]
                    )

                    longitude, latitude = split_point(
                        row[location_idx]
                    )

                    # Construct the output row, replacing each source column
                    # with its two new columns at the same location.
                    output_row = []

                    for i, value in enumerate(row):
                        if i == scheduled_idx:
                            output_row.extend([
                                scheduled_date,
                                scheduled_clock,
                            ])
                        elif i == location_idx:
                            output_row.extend([
                                longitude,
                                latitude,
                            ])
                        else:
                            output_row.append(value)

                    writer.writerow(output_row)

    except RuntimeError as e:
        print(f"{'─' * 50}")
        print(f"Transit Cleaner")
        print(f"{'─' * 50}")
        print(f"  Error:   {e}")
        print(f"{'─' * 50}")
        sys.exit(1)
    except FileNotFoundError:
        print(f"{'─' * 50}")
        print(f"Transit Cleaner")
        print(f"{'─' * 50}")
        print(f"  Error:   Input file not found: {input_file}")
        print(f"{'─' * 50}")
        sys.exit(1)

    print(f"{'─' * 50}")
    print(f"Transit Cleaner")
    print(f"{'─' * 50}")
    print(f"  Month:   {month_name}")
    print(f"  Year:    {year}")
    print(f"  Input:   {input_file.name}")
    print(f"  Output:  {output_file.name}")
    print(f"  Delimiter: {delimiter!r}")
    print(f"  Input columns:  {len(header)}")
    print(f"  Output columns: {len(output_header)}")
    print(f"  Status:  Completed")


if __name__ == "__main__":
    main()