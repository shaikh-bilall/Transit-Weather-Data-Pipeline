"""Download Winnipeg neighborhood boundaries from Winnipeg Open Data."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.downloads import download_file
from utils.filenames import NEIGHBORHOOD_FILENAME
from utils.paths import NEIGHBORHOOD_DIRS
from utils.reporting import describe_status, report_failure, report_success

OPERATION = "Neighborhood Downloader"
DOWNLOAD_URL = "https://data.winnipeg.ca/api/v3/views/8k6x-xxsy/export.csv"


def download_data(processed_dir=NEIGHBORHOOD_DIRS["processed"]):
    processed_dir = Path(processed_dir)
    destination = processed_dir / NEIGHBORHOOD_FILENAME
    processed_dir.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        return destination, "skipped"
    download_file(DOWNLOAD_URL, destination)
    return destination, "downloaded"


def main():
    try:
        destination, status = download_data()
    except (OSError, RuntimeError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, describe_status(destination, status))


if __name__ == "__main__":
    main()
