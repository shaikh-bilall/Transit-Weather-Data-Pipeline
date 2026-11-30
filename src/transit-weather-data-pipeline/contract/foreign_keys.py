"""Dropping the rows whose foreign keys reference no row in data/db/.

Every foreign key schema.sql declares on a table is checked, except keys to
database-owned tables and keys to ``derived`` tables, which a writer builds from
the very rows it keeps. A key with an empty part is NULL, which SQL doesn't
check, unless one of its columns is NOT NULL: then the row can never load.

Rows are matched against the referenced tables' data/db/ files, so the parent
tables must be written first.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from contract.rules import DATABASE_OWNED_TABLES
from contract.table_files import read_header, read_table_rows, shard_filename, single_filename
from contract.tables import Table


class ForeignKeyFilter:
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
        self.dropped = Counter()

    def keep(self, row) -> bool:
        for fk, positions, required, keys in self.checks:
            values = tuple(row[p] for p in positions)
            if _satisfies(values, required, keys):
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
        return "; ".join(_describe_key(fk, found, limit) for fk, found in by_key.items())


def _satisfies(values, required, keys) -> bool:
    if "" in values:
        return not required
    return values in keys


def _describe_key(fk, found, limit) -> str:
    found.sort(key=lambda item: (-item[0], item[1]))
    shown = ", ".join(
        f"{'/'.join(v or 'NULL' for v in values)} x{rows}" for rows, values in found[:limit]
    )
    if len(found) > limit:
        shown += f", {len(found) - limit} more"
    total = sum(rows for rows, _ in found)
    return f"({', '.join(fk.columns)}) not in {fk.table}: {total} row(s) [{shown}]"


def checked_foreign_keys(table: Table, derived=()):
    return [
        fk
        for fk in table.foreign_keys
        if fk.table not in DATABASE_OWNED_TABLES and fk.table not in derived
    ]


def load_references(tables, table: Table, output_dir, year=None, month=None, derived=()):
    """Read the referenced key values of every checked foreign key of ``table``.

    A sharded parent is read from the (``year``, ``month``) shard only: the
    sharded tables are split by Date, and Date is part of every key that
    references them. A parent that hasn't been written is an error, so rows are
    never dropped just because of the order the tables were written in.
    """
    output_dir = Path(output_dir)
    return {
        fk: _referenced_keys(_parent_path(tables[fk.table], table, output_dir, year, month), fk)
        for fk in checked_foreign_keys(table, derived)
    }


def _parent_path(parent: Table, table: Table, output_dir, year, month):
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
    return path


def _referenced_keys(path, fk):
    header = read_header(path) or []
    missing = [c for c in fk.referenced_columns if c not in header]
    if missing:
        raise ValueError(f"{path.name} is missing columns: {missing}.")
    positions = [header.index(c) for c in fk.referenced_columns]
    return {tuple(row[p] for p in positions) for _line, row in read_table_rows(path)}


def foreign_key_filter(tables, table_name, output_dir, year=None, month=None, derived=()):
    table = tables[table_name]
    return ForeignKeyFilter(
        table, load_references(tables, table, output_dir, year, month, derived), derived
    )
