"""Clean an academic year's GTFS stops into one staged CSV.

Extracts stops.txt from each of the year's downloaded GTFS archives (as
data/staging/stops/stops-<archive>.txt), unions them on stop_id with the newest
archive winning, gives the columns readable names, drops the display-only ones
and writes data/staging/stops/Stops-<Year>.csv. stop-neighborhood-merger.py
then writes the processed file.
"""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import (
    STOPS_DIRS,
    extract_gtfs_file,
    published_gtfs_archives,
    report_failure,
    report_success,
    stops_filename,
    union_gtfs_records,
    write_gtfs_csv,
)

OPERATION = "Stops Cleaner"
STOPS_FILENAME = "stops.txt"
STOP_KEY_FIELDS = ("stop_id",)
STOP_COLUMNS_TO_DROP = {"stop_code", "stop_url"}
STOP_COLUMN_RENAME_MAP = {
    "stop_id": "Stop Number",
    "stop_name": "Stop Name",
    "tts_stop_name": "Text-to-Speech Stop Name",
    "stop_desc": "Stop Description",
    "stop_lat": "Latitude",
    "stop_lon": "Longitude",
    "zone_id": "Zone ID",
    "location_type": "Location Type",
    "parent_station": "Parent Station",
    "stop_timezone": "Stop Timezone",
    "wheelchair_boarding": "Wheelchair Boarding",
    "level_id": "Level ID",
    "platform_code": "Platform Code",
}


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Extract and union the GTFS stops of an academic year."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def extract_stops(zip_path, staging_dir=STOPS_DIRS["staging"]):
    """Extract stops.txt from an archive as stops-<archive>.txt in staging."""
    return extract_gtfs_file(zip_path, STOPS_FILENAME, staging_dir)


def union_stops_to_csv(sources, year, staging_dir=STOPS_DIRS["staging"]):
    """Write Stops-<year>.csv: every source's stops, newest archive winning.

    ``sources`` is [(archive, stops.txt path)]. Returns (path, stop count).
    """
    handles = []
    try:
        readers = []
        for archive, stops_path in sources:
            handle = Path(stops_path).open("r", encoding="utf-8-sig", newline="")
            handles.append(handle)
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError(f"{Path(stops_path).name} has no header row.")
            readers.append((archive, reader.fieldnames, reader))
        columns, records = union_gtfs_records(
            readers, STOP_KEY_FIELDS, STOP_COLUMNS_TO_DROP, STOP_COLUMN_RENAME_MAP
        )
    finally:
        for handle in handles:
            handle.close()
    destination = Path(staging_dir) / stops_filename(year)
    return destination, write_gtfs_csv(destination, columns, records)


def clean_stops(year, raw_dir=STOPS_DIRS["raw"], staging_dir=STOPS_DIRS["staging"]):
    """Extract and union a year's stops; return (path, stops, archives)."""
    sources = [
        (archive, extract_stops(zip_path, staging_dir))
        for archive, zip_path in published_gtfs_archives(year, raw_dir)
    ]
    path, count = union_stops_to_csv(sources, year, staging_dir)
    return path, count, [archive for archive, _path in sources]


def main(args=None):
    """Clean an academic year's stops into the staging directory."""
    config = parse_args(args)
    try:
        path, count, archives = clean_stops(config.year)
    except (OSError, ValueError, csv.Error) as error:
        report_failure(OPERATION, error)
        sys.exit(1)

    report_success(
        OPERATION,
        f"{path.name} ({count} stops from {', '.join(archives)}) was written successfully.",
    )


if __name__ == "__main__":
    main()
