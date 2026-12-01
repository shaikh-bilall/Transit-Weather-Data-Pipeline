"""Download the all-time Transit Pass-ups snapshot from Winnipeg Open Data.

The date in a snapshot's filename is the day it was downloaded, not a period of
data in it, so any snapshot taken in or after the requested period covers it.
"""

import argparse
import re
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import add_month_name_argument, resolve_month_name
from utils.downloads import download_file
from utils.filenames import PASSUP_SNAPSHOT_GLOB, PASSUP_SNAPSHOT_PATTERN, passup_snapshot_filename
from utils.paths import PASSUP_DIRS
from utils.reporting import describe_status, report_failure, report_success

OPERATION = "Pass-up Downloader"
DOWNLOAD_URL = "https://data.winnipeg.ca/api/v3/views/mer2-irmb/export.csv"


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Download Winnipeg Transit Pass-ups data for a requested year."
    )
    parser.add_argument(
        "--year", type=int, required=True, help="Year of pass-up data requested (e.g., 2023)"
    )
    add_month_name_argument(parser, required=False)
    return resolve_month_name(parser, parser.parse_args(args))


def snapshot_date(path):
    match = re.fullmatch(PASSUP_SNAPSHOT_PATTERN, path.name)
    if match is None:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y%m%d").date()
    except ValueError:
        return None


def covers_period(download_date, year, month):
    if month is None:
        return download_date.year >= year
    return (download_date.year, download_date.month) >= (year, month)


def find_matching_download(raw_dir, year, month=None):
    """Return the newest snapshot taken in or after the requested period, or None."""
    raw_dir = Path(raw_dir)
    if not raw_dir.exists():
        return None
    matches = [
        (download_date, path)
        for path in raw_dir.glob(PASSUP_SNAPSHOT_GLOB)
        if (download_date := snapshot_date(path)) is not None
        and covers_period(download_date, year, month)
    ]
    if not matches:
        return None
    return max(matches, key=lambda match: match[0])[1]


def download_data(year, raw_dir, month=None, today=None):
    raw_dir = Path(raw_dir)
    existing_download = find_matching_download(raw_dir, year, month)
    if existing_download is not None:
        return existing_download, "skipped"
    destination = raw_dir / passup_snapshot_filename(today or date.today())
    raw_dir.mkdir(parents=True, exist_ok=True)
    download_file(DOWNLOAD_URL, destination)
    return destination, "downloaded"


def main(args=None):
    config = parse_args(args)
    try:
        destination, status = download_data(config.year, PASSUP_DIRS["raw"], month=config.month_num)
    except (OSError, RuntimeError, ValueError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, describe_status(destination, status))


if __name__ == "__main__":
    main()
