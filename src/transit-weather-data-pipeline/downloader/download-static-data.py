"""Download and extract Winnipeg Transit's archived GTFS static data."""

import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import STATIC_DIRS, report_failure, report_success

DOWNLOAD_URL = "https://wtlivewpg.com/Pages/gtfs/2024-12-15.zip"
ZIP_FILENAME = "2024-12-15.zip"


def download_zip(raw_dir=STATIC_DIRS["raw"]):
    """Download the archived GTFS ZIP into the raw static directory."""
    raw_dir = Path(raw_dir)
    destination = raw_dir / ZIP_FILENAME
    raw_dir.mkdir(parents=True, exist_ok=True)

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


def extract_static_data(zip_path, staging_dir=STATIC_DIRS["staging"]):
    """Extract every GTFS ZIP member into the staging static directory."""
    zip_path = Path(zip_path)
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    staging_root = staging_dir.resolve()

    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            members = archive.infolist()
            destinations = []
            for member in members:
                destination = (staging_dir / member.filename).resolve()
                try:
                    destination.relative_to(staging_root)
                except ValueError as error:
                    raise ValueError(
                        f"{member.filename} resolves outside {staging_dir}."
                    ) from error
                destinations.append(destination)

            archive.extractall(staging_dir)
    except zipfile.BadZipFile as error:
        raise ValueError(f"{zip_path.name} is not a valid ZIP file.") from error

    extracted_paths = [
        destination
        for member, destination in zip(members, destinations)
        if not member.is_dir()
    ]
    return extracted_paths, "extracted"


def main():
    """Download and extract the archived GTFS static data."""
    try:
        zip_path, download_status = download_zip()
        if download_status == "skipped":
            message = f"{zip_path.name} is already available."
        else:
            message = f"{zip_path.name} was downloaded successfully."
        report_success("Static Data Downloader", message)

        extracted_paths, _ = extract_static_data(zip_path)
        report_success(
            "Static Data Downloader",
            f"{len(extracted_paths)} file(s) were extracted to "
            f"{STATIC_DIRS['staging']}.",
        )
    except (OSError, RuntimeError, ValueError) as error:
        report_failure("Static Data Downloader", error)
        sys.exit(1)


if __name__ == "__main__":
    main()