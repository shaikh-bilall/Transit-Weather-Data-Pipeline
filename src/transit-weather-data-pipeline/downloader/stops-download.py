"""Download and process Winnipeg Transit's GTFS stops data for an academic year.

An academic year's stops are the union of the GTFS archives around it: the
previous Summer, its Fall and the next Summer (utils.GTFS_STOP_ARCHIVES), so
stops opened or retired during the year are covered. A stop listed by several
archives takes the newest archive's row. A season with no published archive is
reported, not substituted.
"""

import argparse
import csv
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import (
    GTFS_STOP_ARCHIVES,
    GTFS_STOP_SEASONS,
    STOPS_DIRS,
    report_failure,
    report_success,
    stops_filename,
)

ARCHIVE_URL = "https://wtlivewpg.com/Pages/gtfs/{archive}.zip"
STOPS_FILENAME = "stops.txt"
SOURCE_COLUMN = "Source Archive"
STOP_ID_FIELD = "stop_id"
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
        description="Download the GTFS stops of an academic year "
        "(previous Summer, Fall and next Summer archives)."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def archives_for(year):
    """Return [(season, archive)] for an academic year; archive may be None."""
    if year not in GTFS_STOP_ARCHIVES:
        raise ValueError(
            f"No GTFS stop archives are configured for academic year {year}-{year + 1}; "
            f"known years: {sorted(GTFS_STOP_ARCHIVES)}."
        )
    return list(zip(GTFS_STOP_SEASONS, GTFS_STOP_ARCHIVES[year]))


def download_url(archive):
    return ARCHIVE_URL.format(archive=archive)


def download_archive(archive, raw_dir=STOPS_DIRS["raw"]):
    """Download one GTFS archive (YYYY-MM-DD) into the raw stops directory."""
    raw_dir = Path(raw_dir)
    destination = raw_dir / f"{archive}.zip"
    raw_dir.mkdir(parents=True, exist_ok=True)

    if destination.exists():
        return destination, "skipped"

    partial = destination.with_name(destination.name + ".partial")
    try:
        urllib.request.urlretrieve(download_url(archive), str(partial))
        partial.replace(destination)
    except urllib.error.HTTPError as error:
        partial.unlink(missing_ok=True)
        raise RuntimeError(
            f"HTTP {error.code} while downloading {archive}.zip: {error.reason}"
        ) from error
    except urllib.error.URLError as error:
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"Network failure: {error.reason}") from error

    return destination, "downloaded"


def extract_stops(zip_path, staging_dir=STOPS_DIRS["staging"]):
    """Extract stops.txt from an archive as stops-<archive>.txt in staging."""
    zip_path = Path(zip_path)
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    destination = staging_dir / f"stops-{zip_path.stem}.txt"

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


def column_name(field):
    return STOP_COLUMN_RENAME_MAP.get(field, field.replace("_", " ").title())


def union_stops_to_csv(sources, year, staging_dir=STOPS_DIRS["staging"]):
    """Write Stops-<year>.csv: every source's stops, newest archive winning.

    ``sources`` is [(archive, stops.txt path)]; archives are YYYY-MM-DD, so
    they sort by date. Returns (path, stop count).
    """
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    destination = staging_dir / stops_filename(year)

    fieldnames = []
    stops = {}
    for archive, stops_path in sorted(sources):  # oldest first; newer overwrite
        with Path(stops_path).open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if reader.fieldnames is None or STOP_ID_FIELD not in reader.fieldnames:
                raise ValueError(f"{Path(stops_path).name} has no {STOP_ID_FIELD} column.")
            for field in reader.fieldnames:
                name = column_name(field)
                if field not in STOP_COLUMNS_TO_DROP and name not in fieldnames:
                    fieldnames.append(name)
            for row in reader:
                record = {
                    column_name(field): value
                    for field, value in row.items()
                    if field not in STOP_COLUMNS_TO_DROP
                }
                record[SOURCE_COLUMN] = archive
                stops[row[STOP_ID_FIELD]] = record

    with destination.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(
            target, fieldnames=fieldnames + [SOURCE_COLUMN], restval="", extrasaction="ignore"
        )
        writer.writeheader()
        writer.writerows(stops[stop] for stop in sorted(stops))

    return destination, len(stops)


def main(args=None):
    """Download, stage and union an academic year's stops."""
    config = parse_args(args)
    try:
        sources = []
        missing = []
        for season, archive in archives_for(config.year):
            if archive is None:
                missing.append(season)
                continue
            zip_path, status = download_archive(archive)
            report_success(
                "Stops Downloader",
                f"{zip_path.name} ({season}) "
                + ("is already available." if status == "skipped" else "was downloaded successfully."),
            )
            stops_path, _ = extract_stops(zip_path)
            sources.append((archive, stops_path))

        csv_path, count = union_stops_to_csv(sources, config.year)
        note = (
            f" No archive is published for: {', '.join(missing)}." if missing else ""
        )
        report_success(
            "Stops Downloader",
            f"{csv_path.name} ({count} stops from {len(sources)} archive(s)) was "
            f"written successfully.{note}",
        )
    except (OSError, RuntimeError, ValueError, csv.Error) as error:
        report_failure("Stops Downloader", error)
        sys.exit(1)


if __name__ == "__main__":
    main()
