"""Download Transit On-Time Performance data for an entire academic year.

An academic year runs from September of the given year through April of the
following year.  For example, passing --year 2023 downloads the months
Sep-2023, Oct-2023, Nov-2023, Dec-2023, Jan-2024, Feb-2024, Mar-2024, Apr-2024.

This script delegates to monthly-transit-download.py for each individual month.

Usage:
    python academic-year-transit-download.py --year 2023
"""

import argparse
import subprocess
import sys
from pathlib import Path


def parse_args(args=None):
    """Parse command-line arguments for the academic year."""
    parser = argparse.ArgumentParser(
        description="Download Transit data for a full academic year (Sep-Apr)."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Starting year of the academic year (e.g., 2023 downloads Sep-2023 to Apr-2024)",
    )
    return parser.parse_args(args)


def get_academic_year_months(year):
    """Return a list of (year, month) tuples for an academic year.

    An academic year runs from September of *year* through April of *year+1*.
    """
    months = []
    # September (9) through December (12) of the starting year
    for month in range(9, 13):
        months.append((year, month))
    # January (1) through April (4) of the following year
    for month in range(1, 5):
        months.append((year + 1, month))
    return months


def download_month(downloader_script, year, month):
    """Call monthly-transit-download.py for a single month.

    Returns the subprocess return code (0 on success).
    """
    cmd = [
        sys.executable,
        str(downloader_script),
        "--year",
        str(year),
        "--month",
        str(month),
    ]
    print("-" * 50)
    print(f"Downloading Transit data for {year}-{month:02d}")
    print("-" * 50)
    result = subprocess.run(cmd)
    return result.returncode


def main(args=None):
    """Main entry point for the academic-year transit downloader."""
    config = parse_args(args)
    year = config.year

    # Locate the monthly-transit-download.py script (same directory)
    script_dir = Path(__file__).resolve().parent
    downloader_script = script_dir / "monthly-transit-download.py"

    if not downloader_script.exists():
        sys.exit(f"Error: monthly-transit-download.py not found at {downloader_script}")

    months = get_academic_year_months(year)
    print("-" * 50)
    print(f"Transit Academic Year Downloader")
    print("-" * 50)
    print(f"  Academic year: {year} (Sep {year} - Apr {year + 1})")
    print(f"  Months:        {len(months)}")
    for y, m in months:
        print(f"    {y}-{m:02d}")
    print()

    # Download each month sequentially
    failed = []
    for y, m in months:
        returncode = download_month(downloader_script, y, m)
        if returncode != 0:
            failed.append((y, m))

    # Summary
    print("-" * 50)
    if failed:
        print(f"  Status:  {len(months) - len(failed)}/{len(months)} months downloaded")
        print(f"  Failed:  {len(failed)} month(s)")
        for y, m in failed:
            print(f"    {y}-{m:02d}")
        print("-" * 50)
        sys.exit(1)
    else:
        print(f"  Status:  All {len(months)} months completed")
    print("-" * 50)


if __name__ == "__main__":
    main()
