"""The checks applied to every data row of a table file, one rule per class.

Each check is built for one file (its header, table and shared state) and
reports into the file's Problems with the row's line number.
"""

import sqlite3

from contract.rules import COORDINATE_BOUNDS, HOURLY_TIME_COLUMNS, SHARD_DATE_COLUMN
from contract.schema import quote_identifier
from contract.values import hour_of, is_hourly, month_prefix, value_error
from dbcheck.keys import key_digest

VALUE_CACHE_LIMIT = 200_000


class FileContext:
    def __init__(self, filename, table, header, problems):
        self.filename = filename
        self.table = table
        self.header = header
        self.problems = problems
        self.index = {column: position for position, column in enumerate(header)}

    def report(self, reason, line, value=None):
        self.problems.add(self.filename, reason, line, value)

    def has(self, *columns):
        return all(column in self.index for column in columns)


class ValueCheck:
    """Types, formats, lengths and NOT NULL; values already seen valid aren't checked again."""

    def __init__(self, context):
        self.context = context
        self.columns = [context.table.column(c) for c in context.header]
        self.valid = [set() for _ in self.columns]

    def check(self, row, line):
        for column, value, valid in zip(self.columns, row, self.valid):
            if value in valid:
                continue
            reason = value_error(column, value)
            if reason is None:
                if len(valid) < VALUE_CACHE_LIMIT:
                    valid.add(value)
            else:
                self.context.report(f"{column.name} {reason}", line, repr(value) if value else None)


class KeyCheck:
    """Primary key and UNIQUE columns, across this file and the shards in ``shared_keys``.

    A row identical to an earlier row with the same primary key is a duplicate the
    database drops: it is counted in ``duplicates``, not reported.
    """

    def __init__(self, context, shared_keys, duplicates):
        table = context.table
        self.context = context
        self.duplicates = duplicates
        self.keys = [table.primary_key, *table.unique]
        self.positions = [[context.index[c] for c in key] for key in self.keys]
        self.seen = [shared_keys.get(key, set()) for key in self.keys]
        self.key_is_row = set(table.primary_key) == set(context.header)
        self.row_by_key = {}

    def check(self, row, line):
        for k, (key, positions) in enumerate(zip(self.keys, self.positions)):
            values = tuple(row[p] for p in positions)
            if "" in values:
                continue
            digest = key_digest(values)
            if k == 0 and self._is_duplicate_row(digest, row):
                self._count_duplicate()
                return
            if k == 0 and not self.key_is_row:
                self.row_by_key.setdefault(digest, key_digest(row))
            if digest in self.seen[k]:
                label = "primary key" if k == 0 else "UNIQUE"
                self.context.report(f"repeats a {label} ({', '.join(key)})", line, "/".join(values))
            else:
                self.seen[k].add(digest)

    def _is_duplicate_row(self, digest, row):
        return digest in self.seen[0] and (
            self.key_is_row or self.row_by_key.get(digest) == key_digest(row)
        )

    def _count_duplicate(self):
        if self.duplicates is not None:
            self.duplicates[self.context.filename] += 1


class ForeignKeyCheck:
    """A foreign key with an empty part is NULL, which SQL doesn't check."""

    def __init__(self, context, fk, referenced):
        self.context = context
        self.fk = fk
        self.positions = [context.index[c] for c in fk.columns]
        self.referenced = referenced

    def check(self, row, line):
        values = tuple(row[p] for p in self.positions)
        if "" not in values and values not in self.referenced:
            self.context.report(
                f"({', '.join(self.fk.columns)}) not in {self.fk.table}", line, "/".join(values)
            )


class HourlyCheck:
    def __init__(self, context, column, source):
        self.context = context
        self.column = column
        self.source = source
        self.position = context.index[column]
        self.source_position = None if source is None else context.index[source]

    def check(self, row, line):
        value = row[self.position]
        if self.source_position is None:
            if value and not is_hourly(value):
                self.context.report(f"{self.column} is not an hourly time point (HH:00:00)", line, value)
            return
        exact = row[self.source_position]
        if exact and value != hour_of(exact):
            self.context.report(f"{self.column} is not the hour of {self.source}", line, f"{value} vs {exact}")


class CheckConstraintCheck:
    """schema.sql's CHECK constraints, evaluated by SQLite itself rather than restated in Python."""

    FAILURE = "CHECK constraint failed"

    def __init__(self, context, schema_db):
        self.context = context
        self.schema_db = schema_db
        columns = ", ".join(quote_identifier(c) for c in context.header)
        placeholders = ", ".join("?" for _ in context.header)
        self.insert = (
            f"INSERT INTO {quote_identifier(context.table.name)} ({columns}) VALUES ({placeholders})"
        )

    def check(self, row, line):
        self.schema_db.execute("SAVEPOINT row_check")
        try:
            self.schema_db.execute(self.insert, [None if value == "" else value for value in row])
        except sqlite3.IntegrityError as error:
            if str(error).startswith(self.FAILURE):
                constraint = str(error).removeprefix(self.FAILURE).lstrip(": ")
                self.context.report(f"breaks the CHECK {constraint}", line)
        finally:
            self.schema_db.execute("ROLLBACK TO row_check")
            self.schema_db.execute("RELEASE row_check")


class CoordinateCheck:
    """Only bounds a number: a value that isn't a number is a type error, reported by ValueCheck."""

    def __init__(self, context, column, bound):
        self.context = context
        self.column = column
        self.bound = bound
        self.position = context.index[column]

    def check(self, row, line):
        value = row[self.position]
        try:
            outside = bool(value) and abs(float(value)) > self.bound
        except ValueError:
            return
        if outside:
            self.context.report(f"{self.column} is outside +/-{self.bound:g}", line, value)


class ShardMonthCheck:
    def __init__(self, context, period):
        self.context = context
        self.prefix = month_prefix(*period)
        self.position = context.index[SHARD_DATE_COLUMN]

    def check(self, row, line):
        value = row[self.position]
        if value and not value.startswith(self.prefix):
            self.context.report(f"has {SHARD_DATE_COLUMN} outside {self.prefix[:-1]}", line, value)


def build_row_checks(context, references, period, shared_keys, duplicates, schema_db=None):
    table = context.table
    checks = [ValueCheck(context), KeyCheck(context, shared_keys, duplicates)]
    checks += [
        ForeignKeyCheck(context, fk, references[fk])
        for fk in table.foreign_keys
        if context.has(*fk.columns) and fk in references
    ]
    checks += [
        HourlyCheck(context, column, source)
        for (table_name, column), source in HOURLY_TIME_COLUMNS.items()
        if table_name == table.name and context.has(column) and (source is None or context.has(source))
    ]
    if schema_db is not None and table.has_check_constraints:
        checks.append(CheckConstraintCheck(context, schema_db))
    checks += [
        CoordinateCheck(context, column, bound)
        for column, bound in COORDINATE_BOUNDS.items()
        if context.has(column)
    ]
    if period is not None and context.has(SHARD_DATE_COLUMN):
        checks.append(ShardMonthCheck(context, period))
    return checks
