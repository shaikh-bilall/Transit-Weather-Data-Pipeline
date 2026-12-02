"""Calendar months, seasons and academic years.

An academic year runs from September through the following April and is named by
its starting year. September-December is Fall; January-April is Winter.
"""

MONTH_ABBR = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}

MONTH_FULL = {
    1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June",
    7: "July", 8: "August", 9: "September", 10: "October", 11: "November", 12: "December",
}

MONTH_TO_SEASON = {
    "Jan": "Winter", "Feb": "Winter", "Mar": "Winter", "Apr": "Winter",
    "Sep": "Fall", "Oct": "Fall", "Nov": "Fall", "Dec": "Fall",
}

SEASONS = tuple(sorted(set(MONTH_TO_SEASON.values())))

MONTH_NAMES = {
    **{name.lower(): month for month, name in MONTH_ABBR.items()},
    **{name.lower(): month for month, name in MONTH_FULL.items()},
}

ACADEMIC_YEAR_MONTH_ABBR = {
    month: abbreviation
    for month, abbreviation in MONTH_ABBR.items()
    if abbreviation in MONTH_TO_SEASON
}

FALL_MONTHS = range(9, 13)
WINTER_MONTHS = range(1, 5)


def academic_year_of(year, month):
    return year if month >= FALL_MONTHS.start else year - 1


def month_label(year, month):
    return f"{MONTH_ABBR[month]}-{year}"


def academic_year_label(year):
    return f"academic year {year}-{year + 1}"


def academic_year_months(year):
    return [(year, month) for month in FALL_MONTHS] + [
        (year + 1, month) for month in WINTER_MONTHS
    ]


def season_of(month):
    return MONTH_TO_SEASON[MONTH_ABBR[month]]


def season_year(academic_year, season):
    return academic_year if season == "Fall" else academic_year + 1


def season_months(season):
    return [abbreviation for abbreviation, value in MONTH_TO_SEASON.items() if value == season]


def parse_month(text):
    """Accept a month number (1-12) or an English month name or abbreviation."""
    cleaned = text.strip().lower()
    if cleaned in MONTH_NAMES:
        return MONTH_NAMES[cleaned]
    try:
        month = int(cleaned)
    except ValueError as error:
        raise ValueError(
            f"Invalid month: {text!r}. Use a number (1-12) or month name (Jan, February, etc.)."
        ) from error
    if not 1 <= month <= 12:
        raise ValueError(f"Month must be between 1 and 12, got {month}.")
    return month
