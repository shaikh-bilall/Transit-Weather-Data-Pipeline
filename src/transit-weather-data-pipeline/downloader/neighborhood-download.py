"""Download Winnipeg neighborhood boundaries from Winnipeg Open Data."""

import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import NEIGHBORHOOD_DIRS

DOWNLOAD_URL = "https://data.winnipeg.ca/api/v3/views/8k6x-xxsy/export.csv"
FILENAME = "Neighborhoods.csv"


def download_data(processed_dir=NEIGHBORHOOD_DIRS["processed"]):
    """Download the neighborhood dataset into the processed neighborhood directory."""
    processed_dir = Path(processed_dir)
    destination = processed_dir / FILENAME
    processed_dir.mkdir(parents=True, exist_ok=True)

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


def main():
    """Run the neighborhood downloader."""
    print("-" * 50)
    print("Neighborhood Downloader")
    print("-" * 50)
    destination, status = download_data()
    print(f"  File:    {destination}")
    print(f"  Status:  {status.capitalize()}")
    print("-" * 50)


if __name__ == "__main__":
    main()