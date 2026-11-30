"""Download the GTFS archives of an academic year for its routes.

An academic year's routes come from the same GTFS archives as its stops: the
previous Summer, its Fall and the next Summer (utils.GTFS_ARCHIVES), so routes
and destinations added or retired during the year are covered. The archives are
saved in data/raw/gtfs/ (an archive the stops downloader already saved is not
downloaded again); route-cleaner.py extracts and unions their routes. A season
with no published archive is reported, not substituted.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import ROUTES_DIRS, download_gtfs_year, report_failure, report_success

OPERATION = "Routes Downloader"


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Download the GTFS archives of an academic year for its routes "
        "(previous Summer, Fall and next Summer)."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    return parser.parse_args(args)


def download_route_archives(year, raw_dir=ROUTES_DIRS["raw"]):
    """Download the year's published archives; return (paths, unpublished seasons)."""
    return download_gtfs_year(year, OPERATION, raw_dir)


def main(args=None):
    """Download an academic year's GTFS archives."""
    config = parse_args(args)
    try:
        paths, missing = download_route_archives(config.year)
    except (OSError, RuntimeError, ValueError) as error:
        report_failure(OPERATION, error)
        sys.exit(1)

    note = f" No archive is published for: {', '.join(missing)}." if missing else ""
    report_success(
        OPERATION,
        f"{len(paths)} archive(s) of academic year {config.year}-{config.year + 1} "
        f"are available.{note}",
    )


if __name__ == "__main__":
    main()
