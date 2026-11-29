"""Download and process Winnipeg Transit's GTFS stops data.

Stops come from their own archive: the last GTFS package before the June 2025
network overhaul (Primary Transit Network), so the stop numbers cover the
pre-overhaul on-time data as fully as one feed can.
"""

import csv
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import STOPS_DIRS, report_failure, report_success

ARCHIVE_FILENAME = "2025-04-13.zip"
DOWNLOAD_URL = f"https://wtlivewpg.com/Pages/gtfs/{ARCHIVE_FILENAME}"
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


def download_archive(raw_dir=STOPS_DIRS["raw"]):
    """Download the pre-overhaul GTFS archive into the raw stops directory."""
    raw_dir = Path(raw_dir)
    destination = raw_dir / ARCHIVE_FILENAME
    raw_dir.mkdir(parents=True, exist_ok=True)

    if destination.exists():
        return destination, "skipped"

    partial = destination.with_name(destination.name + ".partial")
    try:
        urllib.request.urlretrieve(DOWNLOAD_URL, str(partial))
        partial.replace(destination)
    except urllib.error.HTTPError as error:
        partial.unlink(missing_ok=True)
        raise RuntimeError(
            f"HTTP {error.code} while downloading: {error.reason}"
        ) from error
    except urllib.error.URLError as error:
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"Network failure: {error.reason}") from error

    return destination, "downloaded"


def extract_stops(zip_path, staging_dir=STOPS_DIRS["staging"]):
    """Extract stops.txt from the archive into the stops staging directory."""
    zip_path = Path(zip_path)
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    destination = staging_dir / STOPS_FILENAME

    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            member = next(
                (
                    info
                    for info in archive.infolist()
                    if not info.is_dir() and Path(info.filename).name == STOPS_FILENAME
                ),
                None,
            )
            if member is None:
                raise FileNotFoundError(f"No {STOPS_FILENAME} in {zip_path.name}.")
            destination.write_bytes(archive.read(member))
    except zipfile.BadZipFile as error:
        raise ValueError(f"{zip_path.name} is not a valid ZIP file.") from error

    return destination, "extracted"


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
    """Download, stage and convert Winnipeg Transit stops data."""
    try:
        zip_path, download_status = download_archive()
        if download_status == "skipped":
            message = f"{zip_path.name} is already available."
        else:
            message = f"{zip_path.name} was downloaded successfully."
        report_success("Stops Downloader", message)

        stops_path, _ = extract_stops(zip_path)
        report_success(
            "Stops Downloader",
            f"{stops_path.name} was extracted from {zip_path.name} successfully.",
        )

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