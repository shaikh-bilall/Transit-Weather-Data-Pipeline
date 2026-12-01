"""Union an academic year's GTFS stops into one staged CSV, the newest archive winning per stop.

Columns get readable names and the display-only ones are dropped.
"""

import csv
import sys
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import academic_year_parser
from utils.filenames import stops_filename
from utils.gtfs_archives import published_gtfs_archives
from utils.gtfs_records import extract_gtfs_file, union_gtfs_records, write_gtfs_csv
from utils.paths import STOPS_DIRS
from utils.reporting import report_failure, report_success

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
    parser = academic_year_parser("Extract and union the GTFS stops of an academic year.", flag=True)
    return parser.parse_args(args)


def extract_stops(zip_path, staging_dir=STOPS_DIRS["staging"]):
    return extract_gtfs_file(zip_path, STOPS_FILENAME, staging_dir)


def _open_stops(stack, archive, stops_path):
    handle = stack.enter_context(Path(stops_path).open("r", encoding="utf-8-sig", newline=""))
    reader = csv.DictReader(handle)
    if reader.fieldnames is None:
        raise ValueError(f"{Path(stops_path).name} has no header row.")
    return archive, reader.fieldnames, reader


def union_stops_to_csv(sources, year, staging_dir=STOPS_DIRS["staging"]):
    """Write the year's stops from [(archive, stops.txt path)]; return (path, stop count)."""
    with ExitStack() as stack:
        readers = [_open_stops(stack, archive, stops_path) for archive, stops_path in sources]
        columns, records = union_gtfs_records(
            readers, STOP_KEY_FIELDS, STOP_COLUMNS_TO_DROP, STOP_COLUMN_RENAME_MAP
        )
    destination = Path(staging_dir) / stops_filename(year)
    return destination, write_gtfs_csv(destination, columns, records)


def clean_stops(year, raw_dir=STOPS_DIRS["raw"], staging_dir=STOPS_DIRS["staging"]):
    """Return (path, stop count, archives used)."""
    sources = [
        (archive, extract_stops(zip_path, staging_dir))
        for archive, zip_path in published_gtfs_archives(year, raw_dir)
    ]
    path, count = union_stops_to_csv(sources, year, staging_dir)
    return path, count, [archive for archive, _path in sources]


def main(args=None):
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
