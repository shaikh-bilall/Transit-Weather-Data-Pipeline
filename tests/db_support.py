"""Shared helpers for the data/db/ tests (not a test module itself).

The tests read the real contract, Transit-Weather-DB-Interface's schema.sql, so
they check the writers and the validator against the interface itself. They are
skipped, with a reason, when that project isn't checked out next to this one.
"""

import importlib.machinery
import importlib.util
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PACKAGE_DIR = PROJECT_ROOT / "src" / "transit-weather-data-pipeline"
sys.path.insert(0, str(PACKAGE_DIR))

import utils  # noqa: E402

SCHEMA_SQL = utils.DB_SCHEMA_SQL

requires_schema = unittest.skipUnless(
    SCHEMA_SQL.is_file(),
    f"the database project's schema.sql is not at {SCHEMA_SQL}",
)

ACADEMIC_YEAR = 2023
MONTHS = [(2023, 9), (2023, 10), (2023, 11), (2023, 12), (2024, 1), (2024, 2), (2024, 3), (2024, 4)]


def load_script(relative_path, name=None):
    """Load a hyphen-named pipeline script as a module."""
    path = PACKAGE_DIR / relative_path
    name = name or path.stem.replace("-", "_")
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    loader.exec_module(module)
    return module


def write_csv(path, header, rows, encoding="utf-8", newline="\n"):
    """Write a small CSV (no quoting needed by the fixtures)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [",".join(header)] + [",".join(str(v) for v in row) for row in rows]
    with open(path, "w", encoding=encoding, newline="") as handle:
        handle.write(newline.join(lines) + newline)


POLYGON = '"POLYGON ((-97.2 49.8, -97.1 49.8, -97.1 49.9, -97.2 49.9, -97.2 49.8))"'


def build_valid_db(db_dir, year=ACADEMIC_YEAR):
    """Write a small data/db/ that satisfies the whole contract for ``year``."""
    db_dir = Path(db_dir)
    write_csv(db_dir / "Neighborhood.csv", ["Name", "NeighborhoodID", "Polygon"], [
        ["Downtown", 1, POLYGON],
        ["Wolseley", 2, POLYGON],
    ])
    write_csv(db_dir / "BusStop.csv", ["StopNumber", "StopName", "Latitude", "Longitude", "NeighborhoodName"], [
        ["10001", "Northbound Main at Broadway", "49.89", "-97.14", "Downtown"],
        ["01002", "Westbound Portage at Arlington", "49.88", "-97.17", "Wolseley"],
    ])
    write_csv(db_dir / "BusRoute.csv", ["RouteNumber", "RouteDestination", "RouteName"], [
        ["11", "Polo Park", "Portage-Kildonan"],
        ["BLUE", "Downtown", "BLUE"],
    ])
    write_csv(db_dir / "StoppedAt.csv", ["RouteNumber", "RouteDestination", "StopNumber"], [
        ["11", "Polo Park", "10001"],
        ["11", "Polo Park", "01002"],
        ["BLUE", "Downtown", "10001"],
    ])
    passup_id = 1
    for month_year, month in [(year, m) for m in range(9, 13)] + [(year + 1, m) for m in range(1, 5)]:
        day = f"{month_year:04d}-{month:02d}-01"
        suffix = f"{month_year:04d}-{month:02d}"
        write_csv(db_dir / f"TimeAndWeather-{suffix}.csv",
                  ["Date", "Time", "Temperature", "SnowOnGround", "WindChill", "Precipitation"], [
                      [day, "08:00:00", "-12.5", "10.0", "-20.0", "0.0"],
                      [day, "09:00:00", "", "", "", ""],
                  ])
        write_csv(db_dir / f"Performance-{suffix}.csv",
                  ["RouteNumber", "RouteDestination", "StopNumber", "Date", "Time", "ScheduledTime", "Deviation"], [
                      ["11", "Polo Park", "10001", day, "08:00:00", "08:15:00", "-30"],
                      ["11", "Polo Park", "10001", day, "08:00:00", "08:15:00", "45"],
                      ["BLUE", "Downtown", "10001", day, "09:00:00", "09:59:59", "0"],
                  ])
        write_csv(db_dir / f"PassUp-{suffix}.csv",
                  ["PassUpID", "PassUpType", "Date", "PassUpTime", "Time", "Longitude", "Latitude",
                   "RouteNumber", "RouteDestination", "NeighborhoodName"], [
                      [passup_id, "Full Bus Pass-Up", day, "08:20:00", "08:00:00", "-97.14", "49.89", "11", "Polo Park", "Downtown"],
                      [passup_id + 1, "Wheelchair User Pass-Up", day, "09:05:00", "09:00:00", "-97.5", "50.3", "", "", ""],
                  ])
        passup_id += 2
