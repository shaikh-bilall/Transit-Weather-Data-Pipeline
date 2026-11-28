"""Download Transit On-Time Performance data from the City of Winnipeg Open Data Portal.

Downloads monthly ZIP archives from Azure Blob Storage, extracts the CSV,
and saves it to the staging directory for the cleaning pipeline.

Usage:
    python monthly-transit-download.py --year 2023 --month 7
    python monthly-transit-download.py --year 2023 --month July
"""

import argparse
import sys
import urllib.request
import urllib.error
import zipfile
from pathlib import Path

# Ensure the parent package is importable when running the script directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import MONTH_NAMES, TRANSIT_DIRS

# Base URL pattern for monthly ZIP files
BASE_URL = (
    "https://wpgopendata.blob.core.windows.net"
    "/transit-on-time-archive/on_time_performance_{year}_{month:02d}.zip"
)


def parse_args(args=None):
    """Parse command-line arguments for year and month."""
    parser = argparse.ArgumentParser(
        description="Download Transit On-Time Performance data for a given year and month."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Year of the data to download (e.g., 2023)",
    )
    parser.add_argument(
        "--month",
        type=str,
        required=True,
        help="Month of the data to download (1-12 or name like Jan, January)",
    )
    parsed = parser.parse_args(args)

    # Resolve month name to number
    month_str = parsed.month.strip().lower()
    if month_str in MONTH_NAMES:
        parsed.month_num = MONTH_NAMES[month_str]
    else:
        try:
            parsed.month_num = int(month_str)
        except ValueError:
            parser.error(
                f"Invalid month: {parsed.month!r}. "
                "Use a number (1-12) or month name (Jan, February, etc.)."
            )

    if not 1 <= parsed.month_num <= 12:
        parser.error(f"Month must be between 1 and 12, got {parsed.month_num}.")

    return parsed


def get_download_url(year, month):
    """Construct the direct download URL for the given year and month."""
    return BASE_URL.format(year=year, month=month)


def download_zip(url, dest_path):
    """Download a ZIP file from the given URL to dest_path.

    Returns:
        tuple: (Path to ZIP file, status string - "downloaded" or "skipped")

    Raises:
        SystemExit: If the URL returns a 404 (dataset not found) or other HTTP error.
    """
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    if dest_path.exists():
        print(f"  Skipped: {dest_path.name} already exists.")
        return dest_path, "skipped"

    print(f"  Downloading: {dest_path.name}")
    try:
        urllib.request.urlretrieve(url, str(dest_path))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print("-" * 50)
            print(f"Transit Downloader")
            print("-" * 50)
            print(f"  Error:   Dataset not found - URL returned 404 Not Found.")
            print(f"  URL:     {url}")
            print(f"  Hint:    Check that the year and month are correct and that")
            print(f"           data is available for that period.")
            print("-" * 50)
            sys.exit(1)
        print("-" * 50)
        print(f"Transit Downloader")
        print("-" * 50)
        print(f"  Error:   HTTP {e.code} while downloading: {e.reason}")
        print("-" * 50)
        sys.exit(1)
    except urllib.error.URLError as e:
        print("-" * 50)
        print(f"Transit Downloader")
        print("-" * 50)
        print(f"  Error:   Network failure: {e.reason}")
        print("-" * 50)
        sys.exit(1)

    print(f"  Downloaded: {dest_path.name}")
    return dest_path, "downloaded"


def extract_csv(zip_path, staging_dir):
    """Extract the CSV file from a ZIP archive to the staging directory.

    The ZIP contains a single CSV file. The extracted file is renamed to
    match the expected format: on_time_performance_yyyy_mm.csv

    Returns:
        tuple: (Path to CSV file, status string - "extracted" or "skipped")
    """
    zip_path = Path(zip_path)
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    # Extract year and month from the ZIP filename
    zip_name = zip_path.stem  # e.g., on_time_performance_2023_07
    parts = zip_name.split("_")
    if len(parts) < 5:
        print("-" * 50)
        print(f"Transit Downloader")
        print("-" * 50)
        print(f"  Error:   Unexpected ZIP filename format: {zip_path.name}")
        print("-" * 50)
        sys.exit(1)
    year = parts[3]
    month = parts[4]

    csv_filename = f"on_time_performance_{year}_{month}.csv"
    csv_path = staging_dir / csv_filename

    if csv_path.exists():
        print(f"  Skipped: {csv_filename} already exists.")
        return csv_path, "skipped"

    print(f"  Extracting: {csv_filename}")
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            # Find the CSV file inside the ZIP
            csv_files = [f for f in zf.namelist() if f.endswith(".csv")]
            if not csv_files:
                print("-" * 50)
                print(f"Transit Downloader")
                print("-" * 50)
                print(f"  Error:   No CSV file found inside {zip_path.name}.")
                print(f"  Contents: {zf.namelist()}")
                print("-" * 50)
                sys.exit(1)
            # Extract the first (and typically only) CSV file
            csv_in_zip = csv_files[0]
            with zf.open(csv_in_zip) as src, open(csv_path, "wb") as dst:
                dst.write(src.read())
    except zipfile.BadZipFile:
        print("-" * 50)
        print(f"Transit Downloader")
        print("-" * 50)
        print(f"  Error:   {zip_path.name} is not a valid ZIP file.")
        print("-" * 50)
        sys.exit(1)

    print(f"  Extracted: {csv_filename}")
    return csv_path, "extracted"


def main(args=None):
    """Main entry point for the transit downloader."""
    config = parse_args(args)
    year = config.year
    month = config.month_num

    raw_dir = TRANSIT_DIRS["raw"]
    staging_dir = TRANSIT_DIRS["staging"]

    # Construct paths
    zip_filename = f"on_time_performance_{year}_{month:02d}.zip"
    zip_path = raw_dir / zip_filename
    csv_filename = f"on_time_performance_{year}_{month:02d}.csv"
    csv_path = staging_dir / csv_filename

    if csv_path.exists():
        print(f"  Skipped: {csv_filename} already exists.")
        zip_status = "skipped"
        csv_status = "skipped"
    else:
        # Download ZIP
        zip_path, zip_status = download_zip(get_download_url(year, month), zip_path)

        # Extract CSV
        csv_path, csv_status = extract_csv(zip_path, staging_dir)

    # Determine overall status
    if zip_status == "skipped" and csv_status == "skipped":
        status = "Skipped (CSV already exists)"
    elif zip_status == "skipped" and csv_status == "extracted":
        status = "Completed (ZIP skipped, CSV extracted)"
    elif zip_status == "downloaded" and csv_status == "skipped":
        status = "Completed (ZIP downloaded, CSV skipped)"
    else:
        status = "Completed"

    print("-" * 50)
    print(f"Transit Downloader")
    print("-" * 50)
    print(f"  Year:    {year}")
    print(f"  Month:   {month:02d}")
    print(f"  ZIP:     {zip_path.name}")
    print(f"  CSV:     {csv_path.name}")
    print(f"  Status:  {status}")
    return csv_path


if __name__ == "__main__":
    main()
