"""Fields of the City of Winnipeg transit sources: routes, timestamps and WKT points."""

import re

# School charter routes aren't in the GTFS routes, so they can never match a BusRoute row.
SCHOOL_ROUTE_PATTERN = re.compile(r"S\d+", re.IGNORECASE)


def is_school_route(route_number):
    return bool(SCHOOL_ROUTE_PATTERN.fullmatch(route_number.strip()))


def split_timestamp(value):
    """Split "2024-12-02T07:02:06" or "01/07/2023 00:00" into (date, time); time may be ""."""
    value = value.strip()
    if "T" in value:
        return tuple(value.split("T", 1))
    parts = value.split(None, 1)
    if len(parts) == 2:
        return tuple(parts)
    return value, ""


def split_point(value):
    """Split a WKT "POINT (longitude latitude)" into its two coordinate strings."""
    value = value.strip()
    open_paren = value.find("(")
    close_paren = value.rfind(")")
    if open_paren == -1 or close_paren <= open_paren:
        raise ValueError(f"Invalid POINT value: {value!r}")
    parts = value[open_paren + 1:close_paren].split()
    if len(parts) != 2:
        raise ValueError(f"Invalid POINT coordinates: {value!r}")
    return parts[0], parts[1]


def replace_columns(values, replacements):
    """Replace the values at some positions with several values each, keeping the rest in order."""
    result = []
    for index, value in enumerate(values):
        if index in replacements:
            result.extend(replacements[index])
        else:
            result.append(value)
    return result
