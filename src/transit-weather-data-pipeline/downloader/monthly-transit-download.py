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

from utils import MONTH_NAMES, TRANSIT_DIRS, report_failure, report_success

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
        RuntimeError: If the URL returns an HTTP or network error.
    """
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    if dest_path.exists():
        return dest_path, "skipped"

    try:
        urllib.request.urlretrieve(url, str(dest_path))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise RuntimeError(
                f"Dataset not found (HTTP 404) at {url}; check that data is "
                "available for the requested period."
            ) from e
        raise RuntimeError(f"HTTP {e.code} while downloading: {e.reason}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Network failure: {e.reason}") from e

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
        raise ValueError(f"Unexpected ZIP filename format: {zip_path.name}.")
    year = parts[3]
    month = parts[4]

    csv_filename = f"on_time_performance_{year}_{month}.csv"
    csv_path = staging_dir / csv_filename

    if csv_path.exists():
        return csv_path, "skipped"

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            # Find the CSV file inside the ZIP
            csv_files = [f for f in zf.namelist() if f.endswith(".csv")]
            if not csv_files:
                raise ValueError(f"No CSV file found inside {zip_path.name}.")
            # Extract the first (and typically only) CSV file
            csv_in_zip = csv_files[0]
            with zf.open(csv_in_zip) as src, open(csv_path, "wb") as dst:
                dst.write(src.read())
    except zipfile.BadZipFile as error:
        raise ValueError(f"{zip_path.name} is not a valid ZIP file.") from error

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

    try:
        if csv_path.exists():
            zip_status = None
            csv_status = "skipped"
        else:
            zip_path, zip_status = download_zip(
                get_download_url(year, month), zip_path
            )
            csv_path, csv_status = extract_csv(zip_path, staging_dir)
    except (OSError, RuntimeError, ValueError) as error:
        report_failure("Transit Downloader", error)
        sys.exit(1)

    if zip_status == "downloaded":
        report_success(
            "Transit Downloader",
            f"{zip_path.name} was downloaded successfully.",
        )
    elif zip_status == "skipped":
        report_success(
            "Transit Downloader",
            f"{zip_path.name} is already available.",
        )

    if csv_status == "extracted":
        message = f"{csv_path.name} was extracted successfully."
    else:
        message = f"{csv_path.name} is already available."
    report_success("Transit Downloader", message)
    return csv_path


if __name__ == "__main__":
    main()
