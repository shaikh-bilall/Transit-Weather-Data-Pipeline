#!/usr/bin/env python3
"""Validate data/db/ against the schema.sql contract for an academic year.

Checks the single-file tables (Neighborhood, BusStop, BusRoute, StoppedAt) and
the academic year's monthly shards (TimeAndWeather, Performance, PassUp):

* file names and shard placement, and no CategoryLookUp.csv or stray files;
* UTF-8 without a byte-order mark, and \\n line endings;
* headers against schema.sql (no unknown, missing or database-owned columns);
* types, formats, lengths and NOT NULL;
* primary keys and UNIQUE columns (across every shard of a table);
* every foreign key against the other data/db/ files;
* hourly time points, the PassUp route both-or-neither check, coordinates.

A row that repeats an earlier row of the same file exactly (for Performance,
source rows that differ only in Row ID) is allowed: the database project drops
such duplicates on load. They're counted in a note. A primary key that repeats
with different values elsewhere in the row is an error.
"""

import argparse
import csv
import hashlib
import sys
from collections import Counter, defaultdict
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_DIR))

from utils import load_db_contract

load_db_contract()  # registers contract/db-contract.py as db_contract

from db_contract import (
    BOM,
    BOTH_OR_NEITHER,
    COORDINATE_BOUNDS,
    DATABASE_OWNED_COLUMNS,
    DATABASE_OWNED_TABLES,
    HOURLY_TIME_COLUMNS,
    SHARD_DATE_COLUMN,
    hour_of,
    is_hourly,
    load_schema,
    parse_shard_filename,
    pipeline_tables,
    shard_filename,
    single_filename,
    value_error,
)
from utils import DB_DIRS, DB_SCHEMA_SQL, report_failure, report_success

DB_DIR = DB_DIRS["processed"]
SAMPLE_LINES = 5
SAMPLE_VALUES = 10
VALUE_CACHE_LIMIT = 200_000

# Neighborhood polygons are long WKT strings (up to ~72 KB).
csv.field_size_limit(2**31 - 1)


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Validate data/db/ against schema.sql for an academic year (Sep-Apr)."
    )
    parser.add_argument(
        "year",
        type=int,
        help="Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)",
    )
    parser.add_argument("--schema", type=Path, default=DB_SCHEMA_SQL)
    return parser.parse_args(args)


def get_academic_year_months(year):
    """Return (year, month) pairs from September through the following April."""
    return [(year, month) for month in range(9, 13)] + [
        (year + 1, month) for month in range(1, 5)
    ]


class Problems:
    """Collects problems, grouped by file and reason, with sample lines and values."""

    def __init__(self):
        self._groups = {}

    def add(self, filename, reason, line=None, value=None):
        group = self._groups.get((filename, reason))
        if group is None:
            group = self._groups[(filename, reason)] = [0, [], Counter()]
        group[0] += 1
        if line is not None and len(group[1]) < SAMPLE_LINES:
            group[1].append(line)
        if value is not None:
            group[2][value] += 1

    def __bool__(self):
        return bool(self._groups)

    def messages(self):
        messages = []
        for (filename, reason), (count, lines, values) in self._groups.items():
            where = filename
            if count == 1 and lines:
                where = f"{filename} line {lines[0]}"
            message = f"{where}: {reason}"
            if count > 1:
                message += f" in {count} rows"
                if lines:
                    more = ", ..." if count > len(lines) else ""
                    message += f" (lines {', '.join(map(str, lines))}{more})"
            if values:
                shown = ", ".join(
                    f"{value} x{n}" if n > 1 else str(value)
                    for value, n in values.most_common(SAMPLE_VALUES)
                )
                extra = len(values) - min(len(values), SAMPLE_VALUES)
                message += f"; {len(values)} distinct: {shown}"
                if extra:
                    message += f", and {extra} more"
            messages.append(message)
        return messages


# ------------------------------------------------------------------------ files


def classify_files(db_dir, tables, problems):
    """Return ({table: path}, {table: {(year, month): path}}) of the table files."""
    singles = {}
    shards = defaultdict(dict)
    for path in sorted(Path(db_dir).iterdir()):
        name = path.name
        if path.is_dir():
            problems.add(name, "is a directory; data/db/ holds only table CSVs")
            continue
        shard = parse_shard_filename(name)
        table_name = name[: -len(".csv")] if name.endswith(".csv") else None
        if shard is not None:
            table_name = shard[0]
        if table_name in DATABASE_OWNED_TABLES:
            problems.add(name, f"{table_name} is owned by the database project and must not be written")
            continue
        if table_name not in tables:
            problems.add(name, "is not a table file (<Table>.csv or <Table>-YYYY-MM.csv); the loader ignores it")
            continue
        table = tables[table_name]
        if shard is not None:
            if not table.sharded:
                problems.add(name, f"{table_name} must be a single file, {single_filename(table_name)}")
                continue
            shards[table_name][(shard[1], shard[2])] = path
        else:
            if table.sharded:
                problems.add(name, f"{table_name} must be written as monthly shards, {table_name}-YYYY-MM.csv")
                continue
            singles[table_name] = path
    for table_name in singles:
        if shards.get(table_name):
            problems.add(single_filename(table_name), "exists together with monthly shards of the same table")
    return singles, shards


def check_encoding(path, problems):
    """Report a byte-order mark or carriage returns."""
    with open(path, "rb") as handle:
        if handle.read(len(BOM.encode())) == BOM.encode():
            problems.add(path.name, "starts with a UTF-8 byte-order mark")
        handle.seek(0)
        while True:
            chunk = handle.read(1 << 22)
            if not chunk:
                break
            if b"\r" in chunk:
                problems.add(path.name, "contains carriage returns; line endings must be \\n")
                break


def check_header(path, header, table, problems):
    """Return the column order of the file, or None if the header is unusable."""
    if header is None:
        problems.add(path.name, "has no header row")
        return None
    header = [column.lstrip(BOM) for column in header]
    expected = list(table.csv_columns)
    owned = [c for c in header if c in DATABASE_OWNED_COLUMNS.get(table.name, ())]
    unknown = [c for c in header if c not in expected and c not in owned]
    missing = [c for c in expected if c not in header]
    duplicates = sorted({c for c in header if header.count(c) > 1})
    if owned:
        problems.add(path.name, f"has {owned}, which the database fills itself")
    if unknown:
        problems.add(path.name, f"has columns not in schema.sql {table.name}: {unknown}")
    if missing:
        problems.add(path.name, f"is missing {table.name} columns {missing}")
    if duplicates:
        problems.add(path.name, f"repeats columns {duplicates}")
    if owned or unknown or missing or duplicates:
        return None
    return header


# ------------------------------------------------------------------------- keys


def read_columns(paths, columns):
    """Return the set of tuples of ``columns`` across files (missing columns: none)."""
    values = set()
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.reader(handle)
                header = next(reader, None) or []
                if any(c not in header for c in columns):
                    continue
                indexes = [header.index(c) for c in columns]
                for row in reader:
                    if len(row) == len(header):
                        values.add(tuple(row[i] for i in indexes))
        except (OSError, UnicodeError, csv.Error):
            continue
    return values


def table_paths(table_name, singles, shards):
    if table_name in singles:
        return [singles[table_name]]
    return [path for _period, path in sorted(shards.get(table_name, {}).items())]


def key_digest(values):
    return hashlib.blake2b("\x1f".join(values).encode("utf-8"), digest_size=16).digest()


def cross_shard_keys(table):
    """A sharded table's keys that must be checked across shards.

    A key that contains Date is unique across shards once every row is in its
    Date's shard (checked for every year), so only the other keys need it.
    """
    if not table.sharded:
        return []
    return [k for k in (table.primary_key, *table.unique) if SHARD_DATE_COLUMN not in k]


# ------------------------------------------------------------------------- rows


def validate_file(
    path, table, references, problems, period=None, shared_keys=None, duplicates=None
):
    """Validate one table file.

    ``references`` maps each foreign key to the referenced key values.
    ``shared_keys`` maps a key to the digests already seen in other shards; this
    file's values are added to it. Exact duplicate rows are counted in
    ``duplicates`` (a Counter by filename).
    """
    check_encoding(path, problems)
    filename = path.name
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = check_header(path, next(reader, None), table, problems)
            if header is None:
                return 0
            index = {c: i for i, c in enumerate(header)}
            columns = [table.column(c) for c in header]
            caches = [set() for _ in columns]
            width = len(header)

            shared_keys = shared_keys if shared_keys is not None else {}
            keys = [table.primary_key, *table.unique]
            key_indexes = [[index[c] for c in key] for key in keys]
            seen = [shared_keys.get(key, set()) for key in keys]
            # Whole-row digest per primary key, unless the key is the whole row.
            key_is_row = set(table.primary_key) == set(header)
            row_by_key = {}

            fk_checks = [
                (fk, [index[c] for c in fk.columns], references[fk])
                for fk in table.foreign_keys
                if all(c in index for c in fk.columns) and fk in references
            ]
            hourly = [
                (index[c], None if source is None else index[source], c, source)
                for (t, c), source in HOURLY_TIME_COLUMNS.items()
                if t == table.name and c in index and (source is None or source in index)
            ]
            pairs = [
                [index[c] for c in group]
                for group in BOTH_OR_NEITHER.get(table.name, ())
                if all(c in index for c in group)
            ]
            coordinates = [
                (index[c], bound, c) for c, bound in COORDINATE_BOUNDS.items() if c in index
            ]
            month_prefix = None
            date_index = index.get(SHARD_DATE_COLUMN)
            if period is not None:
                month_prefix = f"{period[0]:04d}-{period[1]:02d}-"

            rows = 0
            for row in reader:
                line = reader.line_num
                rows += 1
                if len(row) != width:
                    problems.add(filename, f"has {len(row)} fields instead of {width}", line)
                    continue

                for i, column in enumerate(columns):
                    value = row[i]
                    cache = caches[i]
                    if value in cache:
                        continue
                    reason = value_error(column, value)
                    if reason is None:
                        if len(cache) < VALUE_CACHE_LIMIT:
                            cache.add(value)
                    else:
                        problems.add(filename, f"{column.name} {reason}", line, repr(value) if value else None)

                for k, (key, positions) in enumerate(zip(keys, key_indexes)):
                    values = tuple(row[p] for p in positions)
                    if "" in values:
                        continue  # reported above: key columns are NOT NULL
                    digest = key_digest(values)
                    if k == 0 and digest in seen[0] and (
                        key_is_row or row_by_key.get(digest) == key_digest(row)
                    ):
                        if duplicates is not None:
                            duplicates[filename] += 1
                        break  # the same row again: the database drops it
                    if k == 0 and not key_is_row:
                        row_by_key.setdefault(digest, key_digest(row))
                    if digest in seen[k]:
                        label = "primary key" if k == 0 else "UNIQUE"
                        problems.add(
                            filename, f"repeats a {label} ({', '.join(key)})", line, "/".join(values)
                        )
                    else:
                        seen[k].add(digest)

                for fk, positions, referenced in fk_checks:
                    values = tuple(row[p] for p in positions)
                    if "" in values:
                        continue  # SQL doesn't check a foreign key with a NULL part
                    if values not in referenced:
                        problems.add(
                            filename,
                            f"({', '.join(fk.columns)}) not in {fk.table}",
                            line,
                            "/".join(values),
                        )

                for time_index, source_index, column, source in hourly:
                    value = row[time_index]
                    if source_index is None:
                        if value and not is_hourly(value):
                            problems.add(filename, f"{column} is not an hourly time point (HH:00:00)", line, value)
                    elif row[source_index] and value != hour_of(row[source_index]):
                        problems.add(filename, f"{column} is not the hour of {source}", line, f"{value} vs {row[source_index]}")

                for positions in pairs:
                    set_count = sum(1 for p in positions if row[p] != "")
                    if 0 < set_count < len(positions):
                        names = ", ".join(header[p] for p in positions)
                        problems.add(filename, f"has only some of ({names}) set; set all or none", line)

                for position, bound, column in coordinates:
                    value = row[position]
                    try:
                        if value and abs(float(value)) > bound:
                            problems.add(filename, f"{column} is outside +/-{bound:g}", line, value)
                    except ValueError:
                        pass  # reported as a type error

                if month_prefix is not None and date_index is not None:
                    value = row[date_index]
                    if value and not value.startswith(month_prefix):
                        problems.add(filename, f"has {SHARD_DATE_COLUMN} outside {month_prefix[:-1]}", line, value)

            if rows == 0:
                problems.add(filename, "has no data rows")
            return rows
    except UnicodeDecodeError as error:
        problems.add(filename, f"is not valid UTF-8 ({error.reason} at byte {error.start})")
    except (OSError, csv.Error) as error:
        problems.add(filename, f"could not be read: {error}")
    return 0


def other_shard_keys(table, paths_to_skip, singles, shards):
    """Digests of cross-shard key values in the shards not being validated."""
    result = {}
    for key in cross_shard_keys(table):
        result[key] = set()
        for path in table_paths(table.name, singles, shards):
            if path not in paths_to_skip:
                result[key].update(
                    key_digest(values) for values in read_columns([path], key) if "" not in values
                )
    return result


def validate_db_data(year, db_dir=DB_DIR, schema_path=DB_SCHEMA_SQL):
    """Return (errors, notes, row counts) for data/db/ and the year's shards."""
    db_dir = Path(db_dir)
    try:
        tables = pipeline_tables(load_schema(schema_path))
    except (OSError, ValueError) as error:
        return [f"Could not read schema.sql: {error}"], [], {}
    if not db_dir.is_dir():
        return [f"Required directory does not exist: {db_dir}"], [], {}

    problems = Problems()
    singles, shards = classify_files(db_dir, tables, problems)

    months = get_academic_year_months(year)
    targets = []
    for table in tables.values():
        if table.sharded:
            for period in months:
                path = shards.get(table.name, {}).get(period)
                if path is None:
                    problems.add(shard_filename(table.name, *period), "is missing")
                else:
                    targets.append((table, path, period))
        elif table.name in singles:
            targets.append((table, singles[table.name], None))
        else:
            problems.add(single_filename(table.name), "is missing")

    # Every referenced key, from every file of the referenced table.
    references = {}
    for table in tables.values():
        for fk in table.foreign_keys:
            if fk.table in tables:
                references[fk] = read_columns(
                    table_paths(fk.table, singles, shards), fk.referenced_columns
                )

    target_paths = {path for _t, path, _p in targets}
    shared = {
        table.name: other_shard_keys(table, target_paths, singles, shards)
        for table in tables.values()
    }
    counts = Counter()
    duplicates = Counter()
    for table, path, period in targets:
        counts[table.name] += validate_file(
            path, table, references, problems, period, shared[table.name], duplicates
        )

    notes = []
    if duplicates:
        notes.append(
            f"{sum(duplicates.values())} row(s) repeat an earlier row exactly and will "
            "be dropped by the database ("
            + ", ".join(f"{name} {n}" for name, n in sorted(duplicates.items()))
            + ")"
        )
    return problems.messages(), notes, dict(counts)


def main(args=None):
    config = parse_args(args)
    errors, notes, counts = validate_db_data(config.year, schema_path=config.schema)
    period = f"academic year {config.year}-{config.year + 1}"
    note_text = f" Notes: {'; '.join(notes)}." if notes else ""

    if errors:
        report_failure("Database CSV Validator", f"{period}: {'; '.join(errors)}.{note_text}")
        return 1

    rows = ", ".join(f"{name} {count}" for name, count in counts.items())
    report_success(
        "Database CSV Validator",
        f"{period} passed validation successfully ({rows} rows).{note_text}",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
