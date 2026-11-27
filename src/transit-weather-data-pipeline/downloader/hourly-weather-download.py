"""Download one month of Environment Canada hourly weather data."""

import argparse
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import date
from email.message import Message
from pathlib import Path
from urllib.parse import urlencode

BASE_URL = "https://climate.weather.gc.ca/climate_data/bulk_data_e.html"
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = PROJECT_ROOT / "data" / "raw" / "weather" / "hourly"
DEFAULT_STATION_ID = 27174


def parse_args(args=None):
    """Parse command-line arguments for year, month, and station ID."""
    parser = argparse.ArgumentParser(
        description="Download Environment Canada hourly weather data for one month."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Year of the data to download (e.g., 2023)",
    )
    parser.add_argument(
        "--month",
        type=int,
        required=True,
        help="Month of the data to download (1-12)",
    )
    parser.add_argument(
        "--station-id",
        type=int,
        default=DEFAULT_STATION_ID,
        help=f"Environment Canada numeric station ID (default: {DEFAULT_STATION_ID})",
    )
    parsed = parser.parse_args(args)

    if not 1840 <= parsed.year <= date.today().year:
        parser.error(
            f"Year must be between 1840 and {date.today().year}, got {parsed.year}."
        )
    if not 1 <= parsed.month <= 12:
        parser.error(f"Month must be between 1 and 12, got {parsed.month}.")
    if parsed.station_id <= 0:
        parser.error(f"Station ID must be a positive number, got {parsed.station_id}.")

    return parsed


def get_download_url(year, month, station_id=DEFAULT_STATION_ID):
    """Construct the Environment Canada hourly CSV download URL."""
    params = {
        "format": "csv",
        "stationID": station_id,
        "Year": year,
        "Month": month,
        "Day": 1,
        "timeframe": 1,
        "submit": "Download Data",
    }
    return f"{BASE_URL}?{urlencode(params)}"


def _get_source_filename(headers):
    """Return the cleaner-compatible CSV filename supplied by ECCC."""
    content_disposition = headers.get("Content-Disposition", "")
    message = Message()
    message["Content-Disposition"] = content_disposition
    filename = message.get_filename()
    expected_pattern = r"en_climate_hourly_.+_\d{2}-\d{4}_P1H\.csv"
    if (
        not filename
        or Path(filename).name != filename
        or not re.fullmatch(expected_pattern, filename, re.IGNORECASE)
    ):
        raise ValueError(
            "The response did not provide a cleaner-compatible hourly CSV filename."
        )
    return filename


def download_csv(url, dest_dir=DATA_DIR):
    """Download the CSV to dest_dir using the filename supplied by ECCC."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    try:
        with urllib.request.urlopen(url) as response:
            filename = _get_source_filename(response.headers)
            dest_path = dest_dir / filename
            if dest_path.exists():
                print(f"  Skipped: {filename} already exists.")
                return dest_path, "skipped"
            content = response.read()
    except urllib.error.HTTPError as error:
        print(f"  Error: HTTP {error.code} while downloading: {error.reason}")
        sys.exit(1)
    except urllib.error.URLError as error:
        print(f"  Error: Network failure: {error.reason}")
        sys.exit(1)
    except ValueError as error:
        print(f"  Error: {error}")
        sys.exit(1)

    if not content:
        print("  Error: The server returned an empty CSV response.")
        sys.exit(1)

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=dest_dir,
            prefix=f".{filename}.",
            suffix=".part",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(content)
        os.replace(temporary_path, dest_path)
    except OSError as error:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        print(f"  Error: Could not save {filename}: {error}")
        sys.exit(1)

    print(f"  Downloaded: {filename}")
    return dest_path, "downloaded"


def main(args=None):
    """Download and report one hourly CSV month."""
    config = parse_args(args)
    dest_dir = Path(DATA_DIR)
    existing_files = sorted(
        path
        for path in dest_dir.glob(
            f"en_climate_hourly_*_{config.month:02d}-{config.year}_P1H.csv"
        )
        if path.is_file()
    )
    if existing_files:
        destination = existing_files[0]
        print(f"  Skipped: {destination.name} already exists.")
        status = "skipped"
    else:
        url = get_download_url(config.year, config.month, config.station_id)
        destination, status = download_csv(url, dest_dir)

    print(f"{'─' * 50}")
    print("Hourly Weather Downloader")
    print(f"{'─' * 50}")
    print(f"  Period:  {config.month:02d}-{config.year}")
    print(f"  Station: {config.station_id}")
    print(f"  File:    {destination.name}")
    print(f"  Status:  {status.capitalize()}")
    print(f"{'─' * 50}")


if __name__ == "__main__":
    main()