"""The data/db/ CSV contract shared with Transit-Weather-DB-Interface.

The table shapes are read from ``contract/schema.sql`` (this repository's copy
of the database schema) by executing its DDL in an in-memory SQLite database and reading the
catalog, so columns, types, NOT NULL, primary keys, UNIQUE constraints and
foreign keys are never copied into Python. The rules that the DDL cannot express
(file layout, encoding, value formats, hourly time points and the CHECKs) are
defined here, once, for both the writers and the validator.
"""

from __future__ import annotations

import csv
import math
import os
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Tables split into monthly shards (<Table>-YYYY-MM.csv) by their Date column.
SHARDED_TABLES = ("TimeAndWeather", "Performance", "PassUp")
SHARD_DATE_COLUMN = "Date"

# Owned by the database project: never written by the pipeline.
DATABASE_OWNED_TABLES = ("CategoryLookUp",)
DATABASE_OWNED_COLUMNS = {"TimeAndWeather": ("Category",)}

# Hourly time points: (table, column) -> the column it is the hour of, or None.
HOURLY_TIME_COLUMNS = {
    ("TimeAndWeather", "Time"): None,
    ("Performance", "Time"): "ScheduledTime",
    ("PassUp", "Time"): "PassUpTime",
}

# Column groups that must be all set or all empty (schema CHECK constraints).
BOTH_OR_NEITHER = {"PassUp": (("RouteNumber", "RouteDestination"),)}

# Coordinate columns and their absolute bounds.
COORDINATE_BOUNDS = {"Latitude": 90.0, "Longitude": 180.0}

CSV_ENCODING = "utf-8"
LINE_TERMINATOR = "\n"
BOM = "﻿"

_SHARD_PATTERN = re.compile(r"(?P<table>[A-Za-z]+)-(?P<year>\d{4})-(?P<month>0[1-9]|1[0-2])\.csv")
_VARCHAR_PATTERN = re.compile(r"VARCHAR\s*\(\s*(\d+)\s*\)")
_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_TIME_PATTERN = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d")
_INTEGER_PATTERN = re.compile(r"-?\d+")
_FLOAT_PATTERN = re.compile(r"-?\d+(?:\.\d+)?")
_HOURLY_PATTERN = re.compile(r"(?:[01]\d|2[0-3]):00:00")


@dataclass(frozen=True)
class Column:
    name: str
    declared_type: str
    kind: str  # DATE, TIME, INTEGER, FLOAT, VARCHAR or TEXT
    max_length: int | None
    not_null: bool  # NOT NULL, or part of the primary key
    primary_key: bool


@dataclass(frozen=True)
class ForeignKey:
    columns: tuple[str, ...]
    table: str
    referenced_columns: tuple[str, ...]


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]
    primary_key: tuple[str, ...]
    unique: tuple[tuple[str, ...], ...]
    foreign_keys: tuple[ForeignKey, ...]

    @property
    def csv_columns(self) -> tuple[str, ...]:
        """The header of this table's CSV files, in schema order."""
        owned = DATABASE_OWNED_COLUMNS.get(self.name, ())
        return tuple(c.name for c in self.columns if c.name not in owned)

    def column(self, name: str) -> Column:
        for column in self.columns:
            if column.name == name:
                return column
        raise KeyError(f"{self.name} has no column {name!r}.")

    @property
    def sharded(self) -> bool:
        return self.name in SHARDED_TABLES


def _column_kind(declared_type: str) -> tuple[str, int | None]:
    declared = declared_type.strip().upper()
    match = _VARCHAR_PATTERN.fullmatch(declared)
    if match:
        return "VARCHAR", int(match.group(1))
    if declared in ("DATE", "TIME", "INTEGER", "FLOAT", "TEXT"):
        return declared, None
    raise ValueError(
        f"schema.sql declares type {declared_type!r}, which the data/db/ contract "
        "does not define."
    )


def load_schema(schema_path) -> dict[str, Table]:
    """Read every table from schema.sql, in declaration order."""
    schema_path = Path(schema_path)
    if not schema_path.is_file():
        raise FileNotFoundError(f"Schema file not found: {schema_path}.")
    ddl = schema_path.read_text(encoding="utf-8-sig")

    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(ddl)
        names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY rowid"
            )
        ]
        tables = {}
        for name in names:
            tables[name] = _read_table(connection, name)
        return tables
    except sqlite3.Error as error:
        raise ValueError(f"Could not execute {schema_path.name}: {error}") from error
    finally:
        connection.close()


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _read_table(connection, name: str) -> Table:
    info = connection.execute(f"PRAGMA table_info({_quote(name)})").fetchall()
    primary_key = tuple(row[1] for row in sorted((r for r in info if r[5] > 0), key=lambda r: r[5]))
    columns = []
    for _, column_name, declared_type, not_null, _default, pk in info:
        kind, max_length = _column_kind(declared_type)
        columns.append(
            Column(
                name=column_name,
                declared_type=declared_type,
                kind=kind,
                max_length=max_length,
                not_null=bool(not_null) or pk > 0,
                primary_key=pk > 0,
            )
        )

    foreign_keys = {}
    for row in connection.execute(f"PRAGMA foreign_key_list({_quote(name)})"):
        key_id, _seq, table, from_column, to_column = row[0], row[1], row[2], row[3], row[4]
        foreign_keys.setdefault(key_id, (table, [], []))
        foreign_keys[key_id][1].append(from_column)
        foreign_keys[key_id][2].append(to_column)

    unique = []
    for row in connection.execute(f"PRAGMA index_list({_quote(name)})"):
        index_name, is_unique, origin = row[1], row[2], row[3]
        if is_unique and origin == "u":
            index_columns = connection.execute(
                f"PRAGMA index_info({_quote(index_name)})"
            ).fetchall()
            unique.append(tuple(r[2] for r in sorted(index_columns)))

    return Table(
        name=name,
        columns=tuple(columns),
        primary_key=primary_key,
        unique=tuple(unique),
        foreign_keys=tuple(
            ForeignKey(tuple(src), table, tuple(dst))
            for _key, (table, src, dst) in sorted(foreign_keys.items())
        ),
    )


def pipeline_tables(tables: dict[str, Table]) -> dict[str, Table]:
    """The tables whose CSVs the pipeline writes."""
    return {name: t for name, t in tables.items() if name not in DATABASE_OWNED_TABLES}


# --------------------------------------------------------------------------- files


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


def open_csv_writer(path):
    """Open a data/db/ CSV for writing: UTF-8 without BOM, RFC 4180 quoting, \\n."""
    handle = open(path, "w", encoding=CSV_ENCODING, newline="")
    return handle, csv.writer(handle, lineterminator=LINE_TERMINATOR)


def write_table_csv(path, header, rows) -> int:
    """Write a data/db/ CSV atomically (temporary file, then replace)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.partial")
    count = 0
    try:
        handle, writer = open_csv_writer(temporary)
        with handle:
            writer.writerow(header)
            for row in rows:
                writer.writerow(row)
                count += 1
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return count


def read_table_rows(path):
    """Yield (line_number, row) for every data row of a data/db/ CSV."""
    with open(path, "r", encoding=CSV_ENCODING, newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        for row in reader:
            yield reader.line_num, row


# --------------------------------------------------------------------------- values


def value_error(column: Column, value: str) -> str | None:
    """Return why ``value`` breaks the contract for ``column``, or None.

    The reason doesn't include the value, so problems can be grouped by it.
    """
    if value == "":
        return "is empty but NOT NULL" if column.not_null else None
    kind = column.kind
    if kind == "DATE":
        if not _DATE_PATTERN.fullmatch(value):
            return "is not a YYYY-MM-DD date"
        try:
            date.fromisoformat(value)
        except ValueError:
            return "is not a real calendar date"
        return None
    if kind == "TIME":
        if not _TIME_PATTERN.fullmatch(value):
            return "is not a 24-hour HH:MM:SS time"
        return None
    if kind == "INTEGER":
        if not _INTEGER_PATTERN.fullmatch(value):
            return "is not an integer"
        return None
    if kind == "FLOAT":
        if not _FLOAT_PATTERN.fullmatch(value) or not math.isfinite(float(value)):
            return "is not a finite decimal number"
        return None
    if kind == "VARCHAR":
        if len(value) > column.max_length:
            return f"is longer than VARCHAR({column.max_length})"
        if value != value.strip():
            return "has leading or trailing whitespace"
        return None
    return None  # TEXT


def is_hourly(value: str) -> bool:
    return bool(_HOURLY_PATTERN.fullmatch(value))


def hour_of(time_value: str) -> str:
    """The hourly time point (HH:00:00) of an HH:MM:SS time."""
    return f"{time_value[:2]}:00:00"


def normalize_float(text: str) -> str:
    """Return a FLOAT field: empty stays empty, otherwise a plain finite decimal."""
    text = text.strip()
    if text == "":
        return ""
    if _FLOAT_PATTERN.fullmatch(text):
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
    """Write a number as a plain decimal; leave anything else for the validator."""
    try:
        return normalize_float(value)
    except ValueError:
        return value


def check_mapping(table: Table, columns) -> None:
    """Fail if a writer's columns aren't exactly the table's CSV columns."""
    expected = list(table.csv_columns)
    if sorted(columns) != sorted(expected):
        raise ValueError(
            f"The {table.name} writer produces {sorted(columns)}, but schema.sql "
            f"declares {expected}. Update the writer for the new schema."
        )


# --------------------------------------------------------------------------- foreign keys


class ForeignKeyFilter:
    """Drop the rows whose foreign keys reference no row in data/db/.

    Every foreign key that schema.sql declares on ``table`` is checked, except:
    keys to database-owned tables, and keys to the ``derived`` tables, which the
    writer builds from the very rows it keeps (Performance -> StoppedAt). Rows are
    in ``table.csv_columns`` order. A key with an empty part is NULL. SQL doesn't
    check a NULL key, so the row is kept, unless one of the key's columns is
    NOT NULL: then the row can never match and is dropped.

    Rows are matched against the referenced tables' data/db/ files, so those
    tables must be written first (see ``load_references``).
    """

    def __init__(self, table: Table, references, derived=()):
        positions = {name: index for index, name in enumerate(table.csv_columns)}
        self.checks = [
            (
                fk,
                [positions[c] for c in fk.columns],
                any(table.column(c).not_null for c in fk.columns),
                references[fk],
            )
            for fk in checked_foreign_keys(table, derived)
        ]
        self.dropped = Counter()  # (foreign key, key values) -> rows dropped

    def keep(self, row) -> bool:
        for fk, positions, required, keys in self.checks:
            values = tuple(row[p] for p in positions)
            if "" in values:
                if not required:
                    continue
            elif values in keys:
                continue
            self.dropped[(fk, values)] += 1
            return False
        return True

    def filter(self, rows):
        for row in rows:
            if self.keep(row):
                yield row

    @property
    def dropped_rows(self) -> int:
        return sum(self.dropped.values())

    def describe(self, limit=5) -> str:
        """Summarize the dropped rows per foreign key, most frequent values first."""
        by_key = {}
        for (fk, values), rows in self.dropped.items():
            by_key.setdefault(fk, []).append((rows, values))
        parts = []
        for fk, found in by_key.items():
            found.sort(key=lambda item: (-item[0], item[1]))
            shown = ", ".join(
                f"{'/'.join(v or 'NULL' for v in values)} x{rows}"
                for rows, values in found[:limit]
            )
            if len(found) > limit:
                shown += f", {len(found) - limit} more"
            parts.append(
                f"({', '.join(fk.columns)}) not in {fk.table}: "
                f"{sum(rows for rows, _ in found)} row(s) [{shown}]"
            )
        return "; ".join(parts)


def checked_foreign_keys(table: Table, derived=()):
    """The foreign keys of ``table`` that the pipeline checks against data/db/."""
    return [
        fk
        for fk in table.foreign_keys
        if fk.table not in DATABASE_OWNED_TABLES and fk.table not in derived
    ]


def load_references(tables, table: Table, output_dir, year=None, month=None, derived=()):
    """Read the referenced key values of every checked foreign key of ``table``.

    A sharded referenced table is read from its (``year``, ``month``) shard
    only. That is enough because the sharded tables are split by Date, and Date
    is part of every key that references them. A missing referenced file is an
    error: rows aren't dropped because a parent table wasn't written.
    """
    output_dir = Path(output_dir)
    references = {}
    for fk in checked_foreign_keys(table, derived):
        parent = tables[fk.table]
        if parent.sharded:
            if year is None or month is None:
                raise ValueError(f"{table.name} references the sharded {parent.name} without a month.")
            path = output_dir / shard_filename(parent.name, year, month)
        else:
            path = output_dir / single_filename(parent.name)
        if not path.is_file():
            raise FileNotFoundError(
                f"{path.name} not found: {parent.name} must be written before {table.name}."
            )
        with open(path, "r", encoding=CSV_ENCODING, newline="") as handle:
            header = next(csv.reader(handle), None) or []
        missing = [c for c in fk.referenced_columns if c not in header]
        if missing:
            raise ValueError(f"{path.name} is missing columns: {missing}.")
        positions = [header.index(c) for c in fk.referenced_columns]
        references[fk] = {
            tuple(row[p] for p in positions) for _line, row in read_table_rows(path)
        }
    return references


def foreign_key_filter(tables, table_name, output_dir, year=None, month=None, derived=()):
    """A ForeignKeyFilter for ``table_name`` against the data/db/ files in ``output_dir``."""
    table = tables[table_name]
    return ForeignKeyFilter(
        table, load_references(tables, table, output_dir, year, month, derived), derived
    )


def normalize_time(text: str) -> str:
    """Return HH:MM:SS for an HH:MM or HH:MM:SS 24-hour time."""
    text = text.strip()
    parts = text.split(":")
    if len(parts) == 2:
        text = f"{text}:00"
    if not _TIME_PATTERN.fullmatch(text):
        raise ValueError(f"{text!r} is not a 24-hour HH:MM or HH:MM:SS time.")
    return text
