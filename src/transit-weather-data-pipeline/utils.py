import csv
import importlib.machinery
import importlib.util
import re
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"

TRANSIT_DIRS = {
    "raw": DATA_DIR / "raw" / "transit",
    "staging": DATA_DIR / "staging" / "transit",
    "processed": DATA_DIR / "processed" / "transit",
}

# GTFS archives (https://wtlivewpg.com/Pages/gtfs/) are shared by the stops and
# routes datasets: each academic year's archives are downloaded once into
# data/raw/gtfs/, and each dataset's cleaner extracts its own files from them.
GTFS_RAW_DIR = DATA_DIR / "raw" / "gtfs"
GTFS_ARCHIVE_URL = "https://wtlivewpg.com/Pages/gtfs/{archive}.zip"

# An academic year's stops and routes are the union of the GTFS archives around
# it: the previous Summer, its Fall, and the next Summer, so stops and routes
# opened or retired during the year are covered. Keyed by the starting year of
# the academic year; None means no archive for that season is published.
GTFS_SEASONS = ("Previous Summer", "Fall", "Next Summer")
GTFS_ARCHIVES = {
    2019: ("2019-06-16", "2019-09-01", "2020-08-02"),
    2020: ("2020-08-02", "2020-09-06", "2021-06-20"),
    2021: ("2021-06-20", "2021-09-05", "2022-06-19"),
    2022: ("2022-06-19", "2022-09-04", "2023-06-18"),
    2023: ("2023-06-18", "2023-09-03", None),  # no Summer 2024 archive
    # No Summer 2024 archive; Summer 2025 (2025-06-29) is the first feed of
    # the Primary Transit Network overhaul, so it is left out.
    2024: (None, "2024-09-01", None),
}

STOPS_DIRS = {
    "raw": GTFS_RAW_DIR,
    "staging": DATA_DIR / "staging" / "stops",
    "processed": DATA_DIR / "processed" / "stops",
}


def stops_filename(year):
    """Staged stops of an academic year: the union of its GTFS archives."""
    return f"Stops-{year}.csv"


def merged_stops_filename(year):
    """Processed stops of an academic year, matched to neighborhoods."""
    return f"Stops-With-Neighborhoods-{year}.csv"


ROUTES_DIRS = {
    "raw": GTFS_RAW_DIR,
    "staging": DATA_DIR / "staging" / "routes",
    "processed": DATA_DIR / "processed" / "routes",
}


def routes_filename(year):
    """Processed routes of an academic year: its (route, destination) pairs."""
    return f"Routes-{year}.csv"


def academic_year_of(year, month):
    """The starting year of the academic year that a calendar month belongs to."""
    return year if month >= 9 else year - 1


# --------------------------------------------------------- route destinations

ROUTE_NUMBER_COLUMN = "Route Number"
ROUTE_DESTINATION_COLUMN = "Route Destination"

# How a source destination was matched to a BusRoute destination of its route.
# Only EXACT and PARTIAL rows are kept; the others are discarded.
DESTINATION_EXACT = "exact"
DESTINATION_PARTIAL = "partial"
DESTINATION_AMBIGUOUS = "ambiguous"
DESTINATION_NO_MATCH = "no match"
DESTINATION_NO_ROUTE = "route not in BusRoute"
DESTINATION_KEPT = (DESTINATION_EXACT, DESTINATION_PARTIAL)

# The route-resolved pass-ups (passup-route-normalizer.py) keep the original
# label and how it was matched; the PassUp writer loads only these rules.
PASSUP_LABEL_COLUMN = "Pass-Up Route Label"
PASSUP_RULE_COLUMN = "Route Resolution"
PASSUP_NO_ROUTE = "no route"  # neither a route number nor a label: loaded with no route
PASSUP_LOADED_RULES = (*DESTINATION_KEPT, PASSUP_NO_ROUTE)

_LEADING_TO = re.compile(r"^to\s+")
_NON_WORD = re.compile(r"[^0-9a-z]+")


def normalize_destination(text):
    """Normalize a destination for comparison ("To St. Mary's & Dakota" -> "st mary s and dakota")."""
    text = _LEADING_TO.sub("", text.strip().lower())
    text = _NON_WORD.sub(" ", text.replace("&", " and "))
    return " ".join("centre" if word == "center" else word for word in text.split())


def _contains_words(outer, inner):
    """Whether ``inner``'s words appear consecutively in ``outer``."""
    return bool(inner) and f" {inner} " in f" {outer} "


def match_destination(destination, candidates):
    """Match a destination to one of its route's BusRoute destinations.

    Returns (rule, matched destination or None). The match is exact, or else
    partial: after normalizing, one contains the other as whole words. A
    destination is kept only if exactly one candidate matches.
    """
    if destination in candidates:
        return DESTINATION_EXACT, destination
    normalized = normalize_destination(destination)
    matches = sorted(
        candidate
        for candidate in candidates
        if _contains_words(normalize_destination(candidate), normalized)
        or _contains_words(normalized, normalize_destination(candidate))
    )
    if len(matches) == 1:
        return DESTINATION_PARTIAL, matches[0]
    return (DESTINATION_AMBIGUOUS if matches else DESTINATION_NO_MATCH), None


def match_route_destination(route_number, destination, destinations_by_route):
    """Match a (route, destination) against {route: destinations}; see match_destination."""
    candidates = destinations_by_route.get(route_number)
    if not candidates:
        return DESTINATION_NO_ROUTE, None
    return match_destination(destination, candidates)


def load_route_destinations(routes_csv):
    """Return {Route Number: {Route Destination}} from a processed Routes-<Year>.csv."""
    routes_csv = Path(routes_csv)
    if not routes_csv.is_file():
        raise FileNotFoundError(f"Routes file not found: {routes_csv}.")
    destinations = {}
    with routes_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [
            c for c in (ROUTE_NUMBER_COLUMN, ROUTE_DESTINATION_COLUMN)
            if c not in (reader.fieldnames or [])
        ]
        if missing:
            raise ValueError(f"{routes_csv.name} is missing columns: {missing}.")
        for row in reader:
            destinations.setdefault(row[ROUTE_NUMBER_COLUMN], set()).add(
                row[ROUTE_DESTINATION_COLUMN]
            )
    return destinations


# ------------------------------------------------------------------ GTFS archives


def gtfs_archives_for(year):
    """Return [(season, archive)] for an academic year; archive may be None."""
    if year not in GTFS_ARCHIVES:
        raise ValueError(
            f"No GTFS archives are configured for academic year {year}-{year + 1}; "
            f"known years: {sorted(GTFS_ARCHIVES)}."
        )
    return list(zip(GTFS_SEASONS, GTFS_ARCHIVES[year]))


def gtfs_archive_url(archive):
    return GTFS_ARCHIVE_URL.format(archive=archive)


def gtfs_archive_path(archive, raw_dir=GTFS_RAW_DIR):
    return Path(raw_dir) / f"{archive}.zip"


def download_gtfs_archive(archive, raw_dir=GTFS_RAW_DIR):
    """Download one GTFS archive (YYYY-MM-DD); return (path, status)."""
    destination = gtfs_archive_path(archive, raw_dir)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        return destination, "skipped"

    partial = destination.with_name(destination.name + ".partial")
    try:
        urllib.request.urlretrieve(gtfs_archive_url(archive), str(partial))
        partial.replace(destination)
    except urllib.error.HTTPError as error:
        partial.unlink(missing_ok=True)
        raise RuntimeError(
            f"HTTP {error.code} while downloading {archive}.zip: {error.reason}"
        ) from error
    except urllib.error.URLError as error:
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"Network failure: {error.reason}") from error
    return destination, "downloaded"


def download_gtfs_year(year, operation, raw_dir=GTFS_RAW_DIR):
    """Download every published archive of an academic year.

    Reports each archive under ``operation``; returns (paths, unpublished seasons).
    """
    paths = []
    missing = []
    for season, archive in gtfs_archives_for(year):
        if archive is None:
            missing.append(season)
            continue
        path, status = download_gtfs_archive(archive, raw_dir)
        report_success(
            operation,
            f"{path.name} ({season}) "
            + ("is already available." if status == "skipped" else "was downloaded successfully."),
        )
        paths.append(path)
    return paths, missing


def published_gtfs_archives(year, raw_dir=GTFS_RAW_DIR):
    """Return [(archive, zip path)] of a year's downloaded archives, oldest first.

    Fails if a published archive hasn't been downloaded.
    """
    archives = [
        (archive, gtfs_archive_path(archive, raw_dir))
        for _season, archive in gtfs_archives_for(year)
        if archive is not None
    ]
    missing = [path.name for _archive, path in archives if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            f"GTFS archives not found in {raw_dir}: {missing}; run the downloader "
            f"for academic year {year}-{year + 1} first."
        )
    return sorted(archives)


def extract_gtfs_file(zip_path, member_name, staging_dir):
    """Extract one GTFS file as <stem>-<archive>.txt; return its path."""
    zip_path = Path(zip_path)
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    destination = staging_dir / f"{Path(member_name).stem}-{zip_path.stem}.txt"
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            member = next(
                (
                    info
                    for info in archive.infolist()
                    if not info.is_dir() and Path(info.filename).name == member_name
                ),
                None,
            )
            if member is None:
                raise FileNotFoundError(f"No {member_name} in {zip_path.name}.")
            destination.write_bytes(archive.read(member))
    except zipfile.BadZipFile as error:
        raise ValueError(f"{zip_path.name} is not a valid ZIP file.") from error
    return destination


def gtfs_column_name(field, rename_map):
    """A readable column name for a GTFS field (e.g. stop_lat -> Latitude)."""
    return rename_map.get(field, field.replace("_", " ").title())


GTFS_SOURCE_COLUMN = "Source Archive"


def union_gtfs_records(sources, key_fields, columns_to_drop, rename_map):
    """Union GTFS rows of several archives, one row per key, newest archive winning.

    ``sources`` is [(archive, fieldnames, rows)]; archives are YYYY-MM-DD, so
    they sort by date. Each row keeps its readable columns (``rename_map``,
    without ``columns_to_drop``) and the archive it came from. Returns
    (columns, [rows sorted by key]); a column missing from an archive is empty.
    """
    columns = []
    records = {}
    for archive, fieldnames, rows in sorted(sources, key=lambda source: source[0]):
        missing = [field for field in key_fields if field not in fieldnames]
        if missing:
            raise ValueError(f"GTFS archive {archive} has no {', '.join(missing)} column.")
        for field in fieldnames:
            name = gtfs_column_name(field, rename_map)
            if field not in columns_to_drop and name not in columns:
                columns.append(name)
        for row in rows:  # oldest archive first, so newer archives overwrite
            record = {
                gtfs_column_name(field, rename_map): value
                for field, value in row.items()
                if field not in columns_to_drop
            }
            record[GTFS_SOURCE_COLUMN] = archive
            records[tuple(row[field] for field in key_fields)] = record
    return columns + [GTFS_SOURCE_COLUMN], [records[key] for key in sorted(records)]


def write_gtfs_csv(destination, columns, records):
    """Write unioned GTFS rows as a UTF-8 CSV; return the row count."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns, restval="", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)
    return len(records)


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
# contract/schema.sql. Staging holds per-month route/stop lists.
DB_DIRS = {
    "staging": DATA_DIR / "staging" / "db",
    "processed": DATA_DIR / "db",
}

# The interface between this project and Transit-Weather-DB-Interface lives in
# this repository, under contract/: schema.sql (the table shapes) and
# db-contract.py (the rules the DDL can't express). Nothing outside the repo is read.
CONTRACT_DIR = Path(__file__).resolve().parent / "contract"
DB_SCHEMA_SQL = CONTRACT_DIR / "schema.sql"
DB_CONTRACT_PY = CONTRACT_DIR / "db-contract.py"


def load_db_contract():
    """Load contract/db-contract.py and register it as the module ``db_contract``.

    The file name has a hyphen, so it can't be imported directly. After this call
    ``import db_contract`` / ``from db_contract import ...`` work as usual.
    """
    module = sys.modules.get("db_contract")
    if module is not None:
        return module
    loader = importlib.machinery.SourceFileLoader("db_contract", str(DB_CONTRACT_PY))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules["db_contract"] = module
    try:
        loader.exec_module(module)
    except BaseException:
        del sys.modules["db_contract"]
        raise
    return module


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
