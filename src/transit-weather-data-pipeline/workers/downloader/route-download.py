"""Download the GTFS archives an academic year's routes are read from.

A season with no published archive is reported, not substituted.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.cli import academic_year_parser
from utils.gtfs_archives import download_gtfs_year
from utils.paths import ROUTES_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Routes Downloader"


def parse_args(args=None):
    parser = academic_year_parser(
        "Download the GTFS archives of an academic year for its routes "
        "(previous Summer, Fall and next Summer).",
        flag=True,
    )
    return parser.parse_args(args)


def download_route_archives(year, raw_dir=ROUTES_DIRS["raw"]):
    return download_gtfs_year(year, OPERATION, raw_dir)


def describe_archives(year, paths, missing):
    note = f" No archive is published for: {', '.join(missing)}." if missing else ""
    return f"{len(paths)} archive(s) of academic year {year}-{year + 1} are available.{note}"


def main(args=None):
    config = parse_args(args)
    try:
        paths, missing = download_route_archives(config.year)
    except (OSError, RuntimeError, ValueError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, describe_archives(config.year, paths, missing))


if __name__ == "__main__":
    main()
