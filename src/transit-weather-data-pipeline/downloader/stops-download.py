"""Stage and process Winnipeg Transit's GTFS stops data."""

import csv
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import STATIC_DIRS, STOPS_DIRS, report_failure, report_success

STOPS_FILENAME = "stops.txt"
OUTPUT_FILENAME = "Stops.csv"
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


def move_stops_to_staging(
    static_dir=STATIC_DIRS["staging"], staging_dir=STOPS_DIRS["staging"]
):
    """Move the extracted stops.txt file into the stops staging directory."""
    static_dir = Path(static_dir)
    staging_dir = Path(staging_dir)
    destination = staging_dir / STOPS_FILENAME

    source = None
    if static_dir.is_dir():
        source = next(
            (path for path in static_dir.rglob(STOPS_FILENAME) if path.is_file()),
            None,
        )
    if source is None:
        if destination.is_file():
            return destination, "skipped"
        raise FileNotFoundError(f"No {STOPS_FILENAME} file found in {static_dir}.")

    staging_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(destination))
    return destination, "moved"


def convert_stops_to_csv(stops_path, staging_dir=STOPS_DIRS["staging"]):
    """Convert staged stops.txt to Stops.csv with readable column names."""
    stops_path = Path(stops_path)
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    destination = staging_dir / OUTPUT_FILENAME

    with stops_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError(f"No header row found in {stops_path}.")

        column_names = {
            field: STOP_COLUMN_RENAME_MAP.get(
                field, field.replace("_", " ").title()
            )
            for field in reader.fieldnames
            if field not in STOP_COLUMNS_TO_DROP
        }
        fieldnames = list(column_names.values())
        with destination.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(
                {
                    output_name: row[source_name]
                    for source_name, output_name in column_names.items()
                }
                for row in reader
            )

    return destination, "converted"


def main():
    """Stage and convert Winnipeg Transit stops data."""
    try:
        stops_path, move_status = move_stops_to_staging()
        if move_status == "skipped":
            message = f"{stops_path.name} is already available."
        else:
            message = f"{stops_path.name} was moved to staging successfully."
        report_success("Stops Downloader", message)

        csv_path, _ = convert_stops_to_csv(stops_path)
        report_success(
            "Stops Downloader",
            f"{csv_path.name} was converted successfully.",
        )
    except (OSError, RuntimeError, ValueError) as error:
        report_failure("Stops Downloader", error)
        sys.exit(1)


if __name__ == "__main__":
    main()