"""data/db/ file names, and reading and writing table CSVs (UTF-8 without BOM, RFC 4180, \\n)."""

from __future__ import annotations

import csv
import os
import re
from pathlib import Path

from contract.rules import CSV_ENCODING, LINE_TERMINATOR

_SHARD_PATTERN = re.compile(
    r"(?P<table>[A-Za-z]+)-(?P<year>\d{4})-(?P<month>0[1-9]|1[0-2])\.csv"
)


def single_filename(table: str) -> str:
    return f"{table}.csv"


def shard_filename(table: str, year: int, month: int) -> str:
    return f"{table}-{int(year):04d}-{int(month):02d}.csv"


def parse_shard_filename(filename: str):
    """Return (table, year, month) for a shard filename, or None."""
    match = _SHARD_PATTERN.fullmatch(filename)
    if match is None:
        return None
    return match.group("table"), int(match.group("year")), int(match.group("month"))


def write_table_csv(path, header, rows) -> int:
    """Write the file atomically and return the number of rows written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.partial")
    try:
        count = _write_rows(temporary, header, rows)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return count


def _write_rows(path, header, rows) -> int:
    count = 0
    with open(path, "w", encoding=CSV_ENCODING, newline="") as handle:
        writer = csv.writer(handle, lineterminator=LINE_TERMINATOR)
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def read_header(path):
    with open(path, "r", encoding=CSV_ENCODING, newline="") as handle:
        return next(csv.reader(handle), None)


def read_table_rows(path):
    """Yield (line_number, row) for every data row."""
    with open(path, "r", encoding=CSV_ENCODING, newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        for row in reader:
            yield reader.line_num, row
