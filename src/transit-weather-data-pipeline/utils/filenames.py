"""The name of every file the pipeline downloads, stages or produces."""

from utils.months import MONTH_ABBR, MONTH_FULL

NEIGHBORHOOD_FILENAME = "Neighborhoods.csv"


def stops_filename(year):
    return f"Stops-{year}.csv"


def merged_stops_filename(year):
    return f"Stops-With-Neighborhoods-{year}.csv"


def routes_filename(year):
    return f"Routes-{year}.csv"


def transit_source_stem(year, month):
    return f"on_time_performance_{year}_{month:02d}"


def transit_filename(year, month):
    return f"Transit-{MONTH_FULL[month]}-{year}.csv"


DAILY_WEATHER_SOURCE_PATTERN = r"en_climate_daily_.+_\d{4}_P1D\.csv"
HOURLY_WEATHER_SOURCE_PATTERN = r"en_climate_hourly_.+_\d{2}-\d{4}_P1H\.csv"


def daily_weather_source_glob(year):
    return f"en_climate_daily_*_{year}_P1D.csv"


def hourly_weather_source_glob(year, month):
    return f"en_climate_hourly_*_{month:02d}-{year}_P1H.csv"


def daily_weather_filename(season, year):
    return f"Daily-Weather-{season}-{year}.csv"


def hourly_weather_filename(year, month):
    return f"Hourly-Weather-{MONTH_ABBR[month]}-{year}.csv"


def merged_weather_filename(year, month):
    return f"Hourly-Weather-{MONTH_ABBR[month]}-{year}-With-Snow.csv"


PASSUP_SNAPSHOT_GLOB = "Transit_Pass-ups_*.csv"
PASSUP_SNAPSHOT_PATTERN = r"Transit_Pass-ups_(\d{8})\.csv"


def passup_snapshot_filename(download_date):
    return f"Transit_Pass-ups_{download_date:%Y%m%d}.csv"


def passup_filename(year, month):
    return f"PassUp-{MONTH_ABBR[month]}-{year}.csv"


def passup_neighborhood_filename(year, month):
    return f"PassUp-{MONTH_ABBR[month]}-{year}-by-Neighborhood.csv"


def passup_resolved_filename(year, month):
    return f"PassUp-{MONTH_ABBR[month]}-{year}-Route-Resolved.csv"


def performance_destinations_filename(year, month):
    return f"Performance-Destinations-{year:04d}-{month:02d}.csv"
