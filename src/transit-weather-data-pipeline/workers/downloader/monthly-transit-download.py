"""Download one month of Transit On-Time Performance data from Winnipeg Open Data.

Usage:
    python monthly-transit-download.py --year 2023 --month 7
    python monthly-transit-download.py --year 2023 --month July
"""

import argparse
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import add_month_name_argument, resolve_month_name
from utils.downloads import download_file
from utils.filenames import transit_source_stem
from utils.paths import TRANSIT_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Transit Downloader"
BASE_URL = (
    "https://wpgopendata.blob.core.windows.net"
    "/transit-on-time-archive/on_time_performance_{year}_{month:02d}.zip"
)


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Download Transit On-Time Performance data for a given year and month."
    )
    parser.add_argument("--year", type=int, required=True, help="Year of the data to download (e.g., 2023)")
    add_month_name_argument(parser, required=True)
    return resolve_month_name(parser, parser.parse_args(args))


def get_download_url(year, month):
    return BASE_URL.format(year=year, month=month)


def download_zip(url, dest_path):
    """Return (zip path, "downloaded" or "skipped")."""
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if dest_path.exists():
        return dest_path, "skipped"
    download_file(
        url,
        dest_path,
        not_found_message=(
            f"Dataset not found (HTTP 404) at {url}; check that data is "
            "available for the requested period."
        ),
    )
    return dest_path, "downloaded"


def _csv_name_for(zip_path):
    parts = zip_path.stem.split("_")
    if len(parts) < 5:
        raise ValueError(f"Unexpected ZIP filename format: {zip_path.name}.")
    return f"on_time_performance_{parts[3]}_{parts[4]}.csv"


def extract_csv(zip_path, staging_dir):
    """Extract the archive's CSV under its month's name; return (csv path, "extracted" or "skipped")."""
    zip_path = Path(zip_path)
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    csv_path = staging_dir / _csv_name_for(zip_path)
    if csv_path.exists():
        return csv_path, "skipped"
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            csv_members = [name for name in archive.namelist() if name.endswith(".csv")]
            if not csv_members:
                raise ValueError(f"No CSV file found inside {zip_path.name}.")
            with archive.open(csv_members[0]) as source, open(csv_path, "wb") as target:
                target.write(source.read())
    except zipfile.BadZipFile as error:
        raise ValueError(f"{zip_path.name} is not a valid ZIP file.") from error
    return csv_path, "extracted"


def download_month(year, month, raw_dir, staging_dir):
    """Return (zip path, zip status or None, csv path, csv status)."""
    stem = transit_source_stem(year, month)
    zip_path = raw_dir / f"{stem}.zip"
    csv_path = staging_dir / f"{stem}.csv"
    if csv_path.exists():
        return zip_path, None, csv_path, "skipped"
    zip_path, zip_status = download_zip(get_download_url(year, month), zip_path)
    csv_path, csv_status = extract_csv(zip_path, staging_dir)
    return zip_path, zip_status, csv_path, csv_status


def describe_month(csv_path, zip_status, csv_status):
    if csv_status == "skipped":
        return f"{csv_path.name} is already available."
    if zip_status == "downloaded":
        return f"{csv_path.name} was downloaded and extracted successfully."
    return f"{csv_path.name} was extracted successfully."


def main(args=None):
    config = parse_args(args)
    try:
        _zip_path, zip_status, csv_path, csv_status = download_month(
            config.year, config.month_num, TRANSIT_DIRS["raw"], TRANSIT_DIRS["staging"]
        )
    except (OSError, RuntimeError, ValueError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, describe_month(csv_path, zip_status, csv_status))
    return csv_path


if __name__ == "__main__":
    main()
