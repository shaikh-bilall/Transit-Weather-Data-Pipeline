"""Reading a processed dataset CSV as the source of a table's rows."""

import csv
from pathlib import Path

from contract.tables import check_mapping
from contract.values import as_float_field


def read_source_records(source_path, required_columns):
    """Yield (location, record) for every row; location is "<file> line <n>"."""
    name = Path(source_path).name
    with open(source_path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{name} has no header row.")
        missing = [column for column in required_columns if column not in reader.fieldnames]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}.")
        for record in reader:
            yield f"{name} line {reader.line_num}", record


def require_month(location, label, value, prefix):
    """Fail unless a YYYY-MM-DD ``value`` is in the month that ``prefix`` (YYYY-MM-) names."""
    if not value.startswith(prefix):
        raise ValueError(
            f"{location}: {label} {value!r} is not a YYYY-MM-DD date in {prefix[:-1]}."
        )


def project_rows(table, column_map, source_path):
    """Yield the table's rows, in schema column order, from a {table column: source column} map."""
    check_mapping(table, column_map)
    float_columns = {c.name for c in table.columns if c.kind == "FLOAT"}
    for _location, record in read_source_records(source_path, list(column_map.values())):
        yield [
            as_float_field(record[column_map[column]])
            if column in float_columns
            else record[column_map[column]]
            for column in table.csv_columns
        ]
