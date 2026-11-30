import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"

TRANSIT_DIRS = {
    "raw": DATA_DIR / "raw" / "transit",
    "staging": DATA_DIR / "staging" / "transit",
    "processed": DATA_DIR / "processed" / "transit",
}

STOPS_DIRS = {
    "raw": DATA_DIR / "raw" / "stops",
    "staging": DATA_DIR / "staging" / "stops",
    "processed": DATA_DIR / "processed" / "stops",
}

# An academic year's stops are the union of the GTFS archives around it: the
# previous Summer, its Fall, and the next Summer, so stops opened or retired
# during the year are covered. A stop in several archives takes the newest.
# Keyed by the starting year of the academic year; None means no archive for
# that season is published (https://wtlivewpg.com/Pages/gtfs/).
GTFS_STOP_SEASONS = ("Previous Summer", "Fall", "Next Summer")
GTFS_STOP_ARCHIVES = {
    2019: ("2019-06-16", "2019-09-01", "2020-08-02"),
    2020: ("2020-08-02", "2020-09-06", "2021-06-20"),
    2021: ("2021-06-20", "2021-09-05", "2022-06-19"),
    2022: ("2022-06-19", "2022-09-04", "2023-06-18"),
    2023: ("2023-06-18", "2023-09-03", None),  # no Summer 2024 archive
    # No Summer 2024 archive; Summer 2025 (2025-06-29) is the first feed of
    # the Primary Transit Network overhaul, so it is left out.
    2024: (None, "2024-09-01", None),
}


def stops_filename(year):
    """Staged stops of an academic year's GTFS archive."""
    return f"Stops-{year}.csv"


def merged_stops_filename(year):
    """Processed stops of an academic year, matched to neighborhoods."""
    return f"Stops-With-Neighborhoods-{year}.csv"


ROUTES_DIRS = {
    "raw": DATA_DIR / "raw" / "routes",
    "staging": DATA_DIR / "staging" / "routes",
    "processed": DATA_DIR / "processed" / "routes",
}

STATIC_DIRS = {
    "raw": DATA_DIR / "raw" / "static",
    "staging": DATA_DIR / "staging" / "static",
}

WEATHER_DIRS = {
    "raw": DATA_DIR / "raw" / "weather",
    "staging": DATA_DIR / "staging" / "weather",
    "processed": DATA_DIR / "processed" / "weather",
}

WEATHER_DAILY_DIRS = {
    state: directory / "daily" for state, directory in WEATHER_DIRS.items()
}
WEATHER_HOURLY_DIRS = {
    state: directory / "hourly" for state, directory in WEATHER_DIRS.items()
}

PASSUP_DIRS = {
    "raw": DATA_DIR / "raw" / "passup",
    "staging": DATA_DIR / "staging" / "passup",
    "processed": DATA_DIR / "processed" / "passup",
}

NEIGHBORHOOD_DIRS = {
    "processed": DATA_DIR / "processed" / "neighborhood",
}
NEIGHBORHOOD_FILENAME = "Neighborhoods.csv"

# The data/db/ output: one CSV per database table (or monthly shards), shaped by
# the database project's schema.sql. Staging holds per-month route/stop lists.
DB_DIRS = {
    "staging": DATA_DIR / "staging" / "db",
    "processed": DATA_DIR / "db",
}

# The interface between this project and Transit-Weather-DB-Interface. The
# database project's copy is the source of truth; it is read, never copied.
DB_SCHEMA_SQL = (
    PROJECT_ROOT.parent
    / "Transit-Weather-DB-Interface"
    / "src"
    / "main"
    / "resources"
    / "schema.sql"
)

# Curated (RouteNumber, pass-up label) -> RouteDestination mappings, with a
# justification for each. Reviewed by the user; committed with the code.
PASSUP_ROUTE_MAPPING_CSV = (
    PROJECT_ROOT / "src" / "transit-weather-data-pipeline" / "mappings"
    / "passup-route-destinations.csv"
)

MONTH_ABBR = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Aug",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dec",
}

MONTH_FULL = {
    1: "January",
    2: "February",
    3: "March",
    4: "April",
    5: "May",
    6: "June",
    7: "July",
    8: "August",
    9: "September",
    10: "October",
    11: "November",
    12: "December",
}

MONTH_TO_SEASON = {
    "Jan": "Winter",
    "Feb": "Winter",
    "Mar": "Winter",
    "Apr": "Winter",
    "Sep": "Fall",
    "Oct": "Fall",
    "Nov": "Fall",
    "Dec": "Fall",
}

MONTH_NAMES = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

ACADEMIC_YEAR_MONTH_ABBR = {
    month: abbreviation
    for month, abbreviation in MONTH_ABBR.items()
    if abbreviation in MONTH_TO_SEASON
}


# School charter routes (S401, S443, ...) are not in the GTFS routes, so they
# have no BusRoute row; the transit and pass-up cleaners drop their records.
SCHOOL_ROUTE_PATTERN = re.compile(r"S\d+", re.IGNORECASE)


def is_school_route(route_number):
    """Whether a route number is a school charter route (S followed by digits)."""
    return bool(SCHOOL_ROUTE_PATTERN.fullmatch(route_number.strip()))


def require_file(path: Path, label: str) -> bool:
    """Return whether a required file and its parent directory exist."""
    path = Path(path)
    return path.parent.is_dir() and path.is_file()


def missing_file_error(path: Path) -> str:
    """Describe why a required file is unavailable."""
    path = Path(path)
    if not path.parent.is_dir():
        return (
            f"required directory not found: {path.parent} "
            f"(needed for {path.name})"
        )
    return f"required file not found: {path}"


def report_success(operation: str, message: str) -> None:
    """Print one concise successful-operation message."""
    print(f"{operation} Success: {message}")


def report_failure(operation: str, error: object) -> None:
    """Print one concise failure message, keeping embedded errors on one line."""
    message = " ".join(str(error).splitlines()).strip()
    print(f"{operation} Failure: {message}")


def has_data_row(rows):
    """Return whether a CSV has a nonblank data row."""
    return any(any(value.strip() for value in row) for row in rows)


def validate_csv_header(header, expected_columns, exact=False):
    """Return schema errors for a CSV header and its expected columns."""
    if header is None:
        return ["CSV schema has no header row."]

    errors = []
    if any(not column.strip() for column in header):
        errors.append("CSV schema contains an empty column name.")
    if len(set(header)) != len(header):
        errors.append("CSV schema contains duplicate column names.")

    if exact:
        if list(header) != list(expected_columns):
            errors.append(
                f"CSV schema does not match the expected header: "
                f"{list(expected_columns)}."
            )
    else:
        missing = [column for column in expected_columns if column not in header]
        if missing:
            errors.append(f"CSV schema is missing required columns: {missing}.")

    return errors


def build_weather_download_params(year, month, station_id, timeframe):
    return {
        "format": "csv",
        "stationID": station_id,
        "Year": year,
        "Month": month,
        "Day": 1,
        "timeframe": timeframe,
        "submit": "Download Data",
    }
