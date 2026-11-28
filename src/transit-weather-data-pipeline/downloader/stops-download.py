"""Download and process Winnipeg Transit's GTFS stops data."""

import csv
import shutil
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import STOPS_DIRS

DOWNLOAD_URL = "https://gtfs.winnipegtransit.com/google_transit.zip"
ZIP_FILENAME = "google_transit.zip"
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


def download_zip(raw_dir=STOPS_DIRS["raw"]):
    """Download the GTFS ZIP into the raw stops directory."""
    raw_dir = Path(raw_dir)
    destination = raw_dir / ZIP_FILENAME
    raw_dir.mkdir(parents=True, exist_ok=True)

    if destination.exists():
        print(f"  Skipped: {destination.name} already exists.")
        return destination, "skipped"

    print(f"  Downloading: {destination.name}")
    try:
        urllib.request.urlretrieve(DOWNLOAD_URL, str(destination))
    except urllib.error.HTTPError as error:
        print(f"  Error: HTTP {error.code} while downloading: {error.reason}")
        print(f"  URL:   {DOWNLOAD_URL}")
        sys.exit(1)
    except urllib.error.URLError as error:
        print(f"  Error: Network failure: {error.reason}")
        sys.exit(1)

    print(f"  Downloaded: {destination.name}")
    return destination, "downloaded"


def extract_stops(zip_path, staging_dir=STOPS_DIRS["staging"]):
    """Extract the stops.txt member from a GTFS ZIP into staging."""
    zip_path = Path(zip_path)
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    destination = staging_dir / STOPS_FILENAME

    if destination.exists():
        print(f"  Skipped: {destination.name} already exists.")
        return destination, "skipped"

    print(f"  Extracting: {destination.name}")
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            stops_member = next(
                (name for name in archive.namelist() if Path(name).name == STOPS_FILENAME),
                None,
            )
            if stops_member is None:
                print(f"  Error: No {STOPS_FILENAME} file found inside {zip_path.name}.")
                sys.exit(1)

            with archive.open(stops_member) as source, destination.open("wb") as target:
                shutil.copyfileobj(source, target)
    except zipfile.BadZipFile:
        print(f"  Error: {zip_path.name} is not a valid ZIP file.")
        sys.exit(1)

    print(f"  Extracted: {destination.name}")
    return destination, "extracted"


def convert_stops_to_csv(stops_path, processed_dir=STOPS_DIRS["processed"]):
    """Convert staged stops.txt to Stops.csv with readable column names."""
    stops_path = Path(stops_path)
    processed_dir = Path(processed_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)
    destination = processed_dir / OUTPUT_FILENAME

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

    print(f"  Converted: {destination.name}")
    return destination, "converted"


def main():
    """Download, extract, and convert Winnipeg Transit stops data."""
    print("-" * 50)
    print("Stops Downloader")
    print("-" * 50)
    zip_path, _ = download_zip()
    stops_path, _ = extract_stops(zip_path)
    csv_path, status = convert_stops_to_csv(stops_path)
    print(f"  File:    {csv_path}")
    print(f"  Status:  {status.capitalize()}")
    print("-" * 50)


if __name__ == "__main__":
    main()