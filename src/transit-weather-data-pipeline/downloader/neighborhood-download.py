"""Download Winnipeg neighborhood boundaries from Winnipeg Open Data."""

import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import NEIGHBORHOOD_DIRS, report_failure, report_success

DOWNLOAD_URL = "https://data.winnipeg.ca/api/v3/views/8k6x-xxsy/export.csv"
FILENAME = "Neighborhoods.csv"


def download_data(processed_dir=NEIGHBORHOOD_DIRS["processed"]):
    """Download the neighborhood dataset into the processed neighborhood directory."""
    processed_dir = Path(processed_dir)
    destination = processed_dir / FILENAME
    processed_dir.mkdir(parents=True, exist_ok=True)

    if destination.exists():
        return destination, "skipped"

    try:
        urllib.request.urlretrieve(DOWNLOAD_URL, str(destination))
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"HTTP {error.code} while downloading: {error.reason}"
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Network failure: {error.reason}") from error

    return destination, "downloaded"


def main():
    """Run the neighborhood downloader."""
    try:
        destination, status = download_data()
    except (OSError, RuntimeError) as error:
        report_failure("Neighborhood Downloader", error)
        sys.exit(1)

    if status == "skipped":
        message = f"{destination.name} is already available."
    else:
        message = f"{destination.name} was downloaded successfully."
    report_success("Neighborhood Downloader", message)


if __name__ == "__main__":
    main()