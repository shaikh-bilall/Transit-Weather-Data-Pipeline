"""Contract rules that schema.sql does not state."""

# Split into monthly shards (<Table>-YYYY-MM.csv) by their Date column.
SHARDED_TABLES = ("TimeAndWeather", "Performance", "PassUp")
SHARD_DATE_COLUMN = "Date"

# Filled by the database project itself; the pipeline never writes them.
DATABASE_OWNED_TABLES = ("CategoryLookUp",)
DATABASE_OWNED_COLUMNS = {"TimeAndWeather": ("Category",)}

# Columns that hold an hourly time point, and the exact time each one is the hour of.
HOURLY_TIME_COLUMNS = {
    ("TimeAndWeather", "Time"): None,
    ("Performance", "Time"): "ScheduledTime",
    ("PassUp", "Time"): "PassUpTime",
}

# FIXME: SQLite's catalog doesn't expose CHECK constraints, so schema.sql's
# both-or-neither CHECKs are duplicated here by hand.
BOTH_OR_NEITHER = {"PassUp": (("RouteNumber", "RouteDestination"),)}

COORDINATE_BOUNDS = {"Latitude": 90.0, "Longitude": 180.0}

CSV_ENCODING = "utf-8"
LINE_TERMINATOR = "\n"
BOM = "﻿"
