"""Download daily and hourly Environment Canada data for an academic year.

An academic year runs from September of the given year through April of the
following year. The downloader fetches daily data for both calendar years and
hourly data for each month in the academic year.

Usage:
    python academic-year-weather-download.py --year 2023
"""

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import MONTH_ABBR


def parse_args(args=None):
    """Parse command-line arguments for the academic year."""
    parser = argparse.ArgumentParser(
        description="Download weather data for a full academic year (Sep-Apr)."
    )
    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Starting year of the academic year (e.g., 2023 downloads Sep-2023 to Apr-2024)",
    )
    parser.add_argument(
        "--station-id",
        type=int,
        help="Environment Canada numeric station ID (defaults to the child downloaders' station)",
    )
    parsed = parser.parse_args(args)

    latest_start_year = date.today().year - 1
    if not 1840 <= parsed.year <= latest_start_year:
        parser.error(
            f"Starting year must be between 1840 and {latest_start_year}, got {parsed.year}."
        )
    if parsed.station_id is not None and parsed.station_id <= 0:
        parser.error(f"Station ID must be a positive number, got {parsed.station_id}.")

    return parsed


def get_academic_year_months(year):
    """Return (year, month) pairs from September through April."""
    months = [(year, month) for month in range(9, 13)]
    months.extend((year + 1, month) for month in range(1, 5))
    return months


def _run_downloader(downloader_script, year, month=None, station_id=None):
    """Run one daily or hourly downloader and return its exit code."""
    command = [sys.executable, str(downloader_script), "--year", str(year)]
    if month is not None:
        command.extend(["--month", str(month)])
    if station_id is not None:
        command.extend(["--station-id", str(station_id)])

    if month is None:
        print(f"Downloading daily weather data for {year}")
    else:
        print(f"Downloading hourly weather data for {MONTH_ABBR[month]}-{year}")
    return subprocess.run(command).returncode


def main(args=None):
    """Download daily and hourly weather data for an academic year."""
    config = parse_args(args)
    script_dir = Path(__file__).resolve().parent
    daily_script = script_dir / "daily-weather-download.py"
    hourly_script = script_dir / "hourly-weather-download.py"

    for downloader_script in (daily_script, hourly_script):
        if not downloader_script.exists():
            sys.exit(f"Error: {downloader_script.name} not found at {downloader_script}")

    year = config.year
    months = get_academic_year_months(year)
    total_downloads = 2 + len(months)
    print("-" * 50)
    print("Weather Academic Year Downloader")
    print("-" * 50)
    print(f"  Academic year: {year} (Sep {year} - Apr {year + 1})")
    print(f"  Daily years:   {year}, {year + 1}")
    print(f"  Hourly months: {len(months)}")
    print()

    failed = []
    for daily_year in (year, year + 1):
        returncode = _run_downloader(
            daily_script, daily_year, station_id=config.station_id
        )
        if returncode != 0:
            failed.append(("Daily", daily_year, None))

    for month_year, month in months:
        returncode = _run_downloader(
            hourly_script,
            month_year,
            month=month,
            station_id=config.station_id,
        )
        if returncode != 0:
            failed.append(("Hourly", month_year, month))

    print("-" * 50)
    if failed:
        print(f"  Status:  {total_downloads - len(failed)}/{total_downloads} downloads completed")
        print(f"  Failed:  {len(failed)} download(s)")
        for cadence, failed_year, failed_month in failed:
            if failed_month is None:
                print(f"    {cadence} {failed_year}")
            else:
                print(f"    {cadence} {MONTH_ABBR[failed_month]}-{failed_year}")
        print("-" * 50)
        sys.exit(1)

    print(f"  Status:  All {total_downloads} downloads completed")
    print("-" * 50)


if __name__ == "__main__":
    main()