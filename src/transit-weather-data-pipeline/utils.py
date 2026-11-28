from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[2] / "data"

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


def require_file(path: Path, label: str) -> bool:
    """Report whether a required file and its parent directory exist."""
    path = Path(path)
    if not path.parent.is_dir():
        print(
            f"  Failed: {label}: required directory not found: {path.parent} "
            f"(needed for {path.name})"
        )
        return False
    if not path.is_file():
        print(f"  Failed: {label}: required file not found: {path}")
        return False
    return True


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
