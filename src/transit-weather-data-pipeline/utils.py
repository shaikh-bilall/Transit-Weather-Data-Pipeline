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

PASSUP_DIRS = {
    "raw": DATA_DIR / "raw" / "passup",
    "staging": DATA_DIR / "staging" / "passup",
    "processed": DATA_DIR / "processed" / "passup",
}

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
