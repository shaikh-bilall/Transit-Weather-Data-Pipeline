"""Where each dataset lives under data/, by stage: raw downloads, staging, processed results."""

from pathlib import Path

# src/transit-weather-data-pipeline/ holds packages/ (importable code) and workers/ (runnable scripts).
PACKAGES_DIR = Path(__file__).resolve().parents[1]
PACKAGE_DIR = PACKAGES_DIR.parent
WORKERS_DIR = PACKAGE_DIR / "workers"
PROJECT_ROOT = PACKAGE_DIR.parents[1]
DATA_DIR = PROJECT_ROOT / "data"


def _stage_dirs(dataset, stages=("raw", "staging", "processed")):
    return {stage: DATA_DIR / stage / dataset for stage in stages}


TRANSIT_DIRS = _stage_dirs("transit")

# The stops and routes datasets are both read from the same GTFS archives.
GTFS_RAW_DIR = DATA_DIR / "raw" / "gtfs"
STOPS_DIRS = {**_stage_dirs("stops"), "raw": GTFS_RAW_DIR}
ROUTES_DIRS = {**_stage_dirs("routes"), "raw": GTFS_RAW_DIR}

WEATHER_DIRS = _stage_dirs("weather")
WEATHER_DAILY_DIRS = {stage: directory / "daily" for stage, directory in WEATHER_DIRS.items()}
WEATHER_HOURLY_DIRS = {stage: directory / "hourly" for stage, directory in WEATHER_DIRS.items()}

PASSUP_DIRS = _stage_dirs("passup")
NEIGHBORHOOD_DIRS = _stage_dirs("neighborhood", stages=("processed",))

DB_DIRS = {
    "staging": DATA_DIR / "staging" / "db",
    "processed": DATA_DIR / "db",
}

# The interface with Transit-Weather-DB-Interface is kept inside this repository.
CONTRACT_DIR = PACKAGES_DIR / "contract"
DB_SCHEMA_SQL = CONTRACT_DIR / "schema.sql"
