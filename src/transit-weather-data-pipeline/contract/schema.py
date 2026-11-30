"""Reading table shapes from schema.sql by running its DDL in SQLite and reading the catalog."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from contract.tables import Column, ForeignKey, Table

_VARCHAR_PATTERN = re.compile(r"VARCHAR\s*\(\s*(\d+)\s*\)")
_CHECK_PATTERN = re.compile(r"\bCHECK\s*\(", re.IGNORECASE)
_PLAIN_KINDS = ("DATE", "TIME", "INTEGER", "FLOAT", "TEXT")


def open_schema_database(schema_path):
    """Return an empty in-memory SQLite database built from schema.sql."""
    schema_path = Path(schema_path)
    if not schema_path.is_file():
        raise FileNotFoundError(f"Schema file not found: {schema_path}.")
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(schema_path.read_text(encoding="utf-8-sig"))
    except sqlite3.Error as error:
        connection.close()
        raise ValueError(f"Could not execute {schema_path.name}: {error}") from error
    return connection


def load_schema(schema_path) -> dict[str, Table]:
    """Return every table of schema.sql, in declaration order."""
    connection = open_schema_database(schema_path)
    try:
        return {name: _read_table(connection, name, sql) for name, sql in _tables(connection)}
    except sqlite3.Error as error:
        raise ValueError(f"Could not read {Path(schema_path).name}: {error}") from error
    finally:
        connection.close()


def _tables(connection):
    """Return [(name, CREATE TABLE statement)] in declaration order."""
    rows = connection.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY rowid"
    )
    return rows.fetchall()


def quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _read_table(connection, name: str, create_sql: str) -> Table:
    info = connection.execute(f"PRAGMA table_info({quote_identifier(name)})").fetchall()
    return Table(
        name=name,
        columns=tuple(_read_column(row) for row in info),
        primary_key=_read_primary_key(info),
        unique=_read_unique(connection, name),
        foreign_keys=_read_foreign_keys(connection, name),
        has_check_constraints=bool(_CHECK_PATTERN.search(create_sql or "")),
    )


def _read_column(info_row) -> Column:
    _cid, name, declared_type, not_null, _default, pk = info_row
    kind, max_length = _column_kind(declared_type)
    return Column(
        name=name,
        declared_type=declared_type,
        kind=kind,
        max_length=max_length,
        not_null=bool(not_null) or pk > 0,
        primary_key=pk > 0,
    )


def _column_kind(declared_type: str) -> tuple[str, int | None]:
    declared = declared_type.strip().upper()
    match = _VARCHAR_PATTERN.fullmatch(declared)
    if match:
        return "VARCHAR", int(match.group(1))
    if declared in _PLAIN_KINDS:
        return declared, None
    raise ValueError(
        f"schema.sql declares type {declared_type!r}, which the data/db/ contract "
        "does not define."
    )


def _read_primary_key(info) -> tuple[str, ...]:
    key_rows = sorted((row for row in info if row[5] > 0), key=lambda row: row[5])
    return tuple(row[1] for row in key_rows)


def _read_foreign_keys(connection, name: str) -> tuple[ForeignKey, ...]:
    keys = {}
    for row in connection.execute(f"PRAGMA foreign_key_list({quote_identifier(name)})"):
        key_id, _seq, table, from_column, to_column = row[:5]
        _table, columns, referenced = keys.setdefault(key_id, (table, [], []))
        columns.append(from_column)
        referenced.append(to_column)
    return tuple(
        ForeignKey(tuple(columns), table, tuple(referenced))
        for _key, (table, columns, referenced) in sorted(keys.items())
    )


def _read_unique(connection, name: str) -> tuple[tuple[str, ...], ...]:
    unique = []
    for row in connection.execute(f"PRAGMA index_list({quote_identifier(name)})"):
        index_name, is_unique, origin = row[1], row[2], row[3]
        if is_unique and origin == "u":
            index_columns = connection.execute(
                f"PRAGMA index_info({quote_identifier(index_name)})"
            ).fetchall()
            unique.append(tuple(r[2] for r in sorted(index_columns)))
    return tuple(unique)
