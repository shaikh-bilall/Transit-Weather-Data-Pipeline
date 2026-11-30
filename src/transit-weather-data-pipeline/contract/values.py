"""The text format of each column type in a data/db/ CSV. An empty field means NULL."""

from __future__ import annotations

import math
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from contract.tables import Column

_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_TIME_PATTERN = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d")
_INTEGER_PATTERN = re.compile(r"-?\d+")
_FLOAT_PATTERN = re.compile(r"-?\d+(?:\.\d+)?")
_HOURLY_PATTERN = re.compile(r"(?:[01]\d|2[0-3]):00:00")


def value_error(column: Column, value: str) -> str | None:
    """Return why ``value`` breaks the contract for ``column``, or None.

    The reason never includes the value, so problems can be grouped by reason.
    """
    if value == "":
        return "is empty but NOT NULL" if column.not_null else None
    check = _KIND_CHECKS.get(column.kind)
    return check(column, value) if check else None


def _date_error(_column, value):
    if not _DATE_PATTERN.fullmatch(value):
        return "is not a YYYY-MM-DD date"
    try:
        date.fromisoformat(value)
    except ValueError:
        return "is not a real calendar date"
    return None


def _time_error(_column, value):
    return None if _TIME_PATTERN.fullmatch(value) else "is not a 24-hour HH:MM:SS time"


def _integer_error(_column, value):
    return None if _INTEGER_PATTERN.fullmatch(value) else "is not an integer"


def _float_error(_column, value):
    if not _FLOAT_PATTERN.fullmatch(value) or not math.isfinite(float(value)):
        return "is not a finite decimal number"
    return None


def _varchar_error(column, value):
    if len(value) > column.max_length:
        return f"is longer than VARCHAR({column.max_length})"
    if value != value.strip():
        return "has leading or trailing whitespace"
    return None


_KIND_CHECKS = {
    "DATE": _date_error,
    "TIME": _time_error,
    "INTEGER": _integer_error,
    "FLOAT": _float_error,
    "VARCHAR": _varchar_error,
}


def is_hourly(value: str) -> bool:
    return bool(_HOURLY_PATTERN.fullmatch(value))


def hour_of(time_value: str) -> str:
    return f"{time_value[:2]}:00:00"


def normalize_time(text: str) -> str:
    """Return HH:MM:SS for an HH:MM or HH:MM:SS 24-hour time."""
    text = text.strip()
    if len(text.split(":")) == 2:
        text = f"{text}:00"
    if not _TIME_PATTERN.fullmatch(text):
        raise ValueError(f"{text!r} is not a 24-hour HH:MM or HH:MM:SS time.")
    return text


def normalize_float(text: str) -> str:
    """Return a FLOAT field: empty stays empty, anything else becomes a plain finite decimal."""
    text = text.strip()
    if text == "" or _FLOAT_PATTERN.fullmatch(text):
        return text
    try:
        number = Decimal(text)
    except InvalidOperation as error:
        raise ValueError(f"{text!r} is not a number.") from error
    if not number.is_finite():
        raise ValueError(f"{text!r} is not a finite number.")
    formatted = format(number, "f")
    if not _FLOAT_PATTERN.fullmatch(formatted):
        raise ValueError(f"{text!r} cannot be written as a plain decimal.")
    return formatted


def as_float_field(value: str) -> str:
    """Like normalize_float, but leaves a non-number as it is for the validator to report."""
    try:
        return normalize_float(value)
    except ValueError:
        return value


def month_prefix(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}-"
