"""Unioning a table's rows over every academic year's processed file.

The newest year wins for a key. Rows already in data/db/ that no present year
lists are kept, so adding a year never drops another year's rows.
"""

import re
from pathlib import Path

from contract.table_files import read_header, read_table_rows
from dbwrite.source_rows import project_rows


def yearly_files(directory, pattern):
    """Return [(year, path)], oldest first, of files whose name ``pattern`` matches with a year group."""
    directory = Path(directory)
    if not directory.is_dir():
        return []
    found = []
    for path in directory.iterdir():
        match = re.fullmatch(pattern, path.name)
        if match and path.is_file():
            found.append((int(match.group(1)), path))
    return sorted(found)


def union_yearly_rows(table, column_map, key_columns, files, existing_path, source):
    """Return (rows sorted by key, years used)."""
    if not files:
        raise FileNotFoundError(f"No {source}; run its exporter for at least one academic year.")
    keys = [table.csv_columns.index(column) for column in key_columns]
    rows = {}
    for row in _existing_rows(table, existing_path):
        rows[tuple(row[k] for k in keys)] = row
    for _year, path in files:
        for row in project_rows(table, column_map, path):
            rows[tuple(row[k] for k in keys)] = row
    return [rows[key] for key in sorted(rows)], [year for year, _path in files]


def _existing_rows(table, existing_path):
    existing_path = Path(existing_path)
    if not existing_path.is_file():
        return []
    header = read_header(existing_path)
    if header is None or tuple(header) != table.csv_columns:
        return []
    return [row for _line, row in read_table_rows(existing_path)]
