"""Download the all-time Transit Pass-ups dataset from Winnipeg Open Data.

Usage:
    python passup-download.py --year 2023
"""

import argparse
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import MONTH_NAMES, PASSUP_DIRS, report_failure, report_success

DOWNLOAD_URL = (
    "https://data.winnipeg.ca/api/v3/views/mer2-irmb/export.csv"
)
FILENAME_PATTERN = re.compile(r"Transit_Pass-ups_(\d{8})\.csv")


def parse_args(args=None):
    """Parse command-line arguments for the requested data year."""
    parser = argparse.ArgumentParser(
        description="Download Winnipeg Transit Pass-ups data for a requested year."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Year of pass-up data requested (e.g., 2023)",
    )
    parser.add_argument(
        "--month",
        type=str,
        help="Optional month (1-12 or name like Jan, January)",
    )
    parsed = parser.parse_args(args)

    parsed.month_num = None
    if parsed.month is not None:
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


def find_matching_download(raw_dir, year, month=None):
    """Return the newest snapshot downloaded in or after the requested period.

    The year in a pass-up filename is the snapshot's download year, not a
    year of data contained in the file. A snapshot dated in or after the
    requested year and month can therefore satisfy the request.
    """
    raw_dir = Path(raw_dir)
    matches = []

    if not raw_dir.exists():
        return None

    for path in raw_dir.glob("Transit_Pass-ups_*.csv"):
        match = FILENAME_PATTERN.fullmatch(path.name)
        if match is None:
            continue

        try:
            download_date = datetime.strptime(match.group(1), "%Y%m%d").date()
        except ValueError:
            continue

        if month is None:
            matches_request = download_date.year >= year
        else:
            matches_request = (download_date.year, download_date.month) >= (
                year,
                month,
            )
        if matches_request:
            matches.append((download_date, path))

    if not matches:
        return None
    return max(matches, key=lambda match: match[0])[1]


def download_data(year, raw_dir, month=None, today=None):
    """Download all pass-up records unless a suitable snapshot exists."""
    raw_dir = Path(raw_dir)
    existing_download = find_matching_download(raw_dir, year, month)
    if existing_download is not None:
        requested_period = (
            f"{year}-{month:02d}" if month is not None else str(year)
        )
        return existing_download, "skipped"

    download_date = today or date.today()
    destination = raw_dir / f"Transit_Pass-ups_{download_date:%Y%m%d}.csv"
    raw_dir.mkdir(parents=True, exist_ok=True)

    try:
        urllib.request.urlretrieve(DOWNLOAD_URL, str(destination))
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"HTTP {error.code} while downloading: {error.reason}"
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Network failure: {error.reason}") from error

    return destination, "downloaded"


def main(args=None):
    """Run the pass-up downloader."""
    config = parse_args(args)
    raw_dir = PASSUP_DIRS["raw"]

    try:
        destination, status = download_data(
            config.year, raw_dir, month=config.month_num
        )
    except (OSError, RuntimeError, ValueError) as error:
        report_failure("Pass-up Downloader", error)
        sys.exit(1)

    if status == "skipped":
        message = f"{destination.name} is already available."
    else:
        message = f"{destination.name} was downloaded successfully."
    report_success("Pass-up Downloader", message)


if __name__ == "__main__":
    main()