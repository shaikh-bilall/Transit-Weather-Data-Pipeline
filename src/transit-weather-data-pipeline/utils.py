from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[2] / "data"

TRANSIT_DIRS = {
    "raw": DATA_DIR / "raw" / "transit",
    "staging": DATA_DIR / "staging" / "transit",
    "processed": DATA_DIR / "processed" / "transit",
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
    "raw": DATA_DIR / "raw" / "neighborhood",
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

MONTH_ALIASES = {**MONTH_NAMES, "sept": 9}

DOWNLOAD_DATASET_CHOICES = {
    "w": "weather",
    "t": "transit",
    "p": "passup",
    "b": "both",
}

DOWNLOAD_PERIOD_CHOICES = {"m": "month", "a": "academic"}

DAILY_WEATHER_COLUMN_MAP = {
    "Longitude (x)": "Station Longitude",
    "Latitude (y)": "Station Latitude",
    "Station Name": "Station Name",
    "Climate ID": "Station Climate ID",
    "Snow on Grnd (cm)": "Snow On Ground (cm)",
}

# noinspection SpellCheckingInspection
HOURLY_WEATHER_COLUMN_MAP = {
    "Longitude (x)": "Station Longitude",
    "Latitude (y)": "Station Latitude",
    "Station Name": "Station Name",
    "Climate ID": "Station Climate ID",
    "Time (LST)": "Time (LST)",
    "Temp (°C)": "Temperature (Celsius)",
    "Precip. Amount (mm)": "Precipitation (mm)",
    "Wind Chill": "Wind Chill",
}

WEATHER_MERGER_KEY_DTYPES = {"Date": str}

PASSUP_NEIGHBORHOOD_RENAME_MAP = {"Name": "neighborhood"}
STOP_CSV_DTYPES = {"Stop Number": str}
STOP_MATCH_RENAME_MAP = {"Name": "matches"}


def snapshot_file_metadata(directory: Path) -> dict[Path, tuple[int, int]]:
    if not directory.exists():
        return {}
    return {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in directory.rglob("*")
        if path.is_file()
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
