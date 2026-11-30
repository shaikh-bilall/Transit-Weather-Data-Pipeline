"""Checks of a processed CSV's header and data rows, shared by the dataset validators."""

import csv
from pathlib import Path


def has_data_row(rows):
    return any(any(value.strip() for value in row) for row in rows)


def validate_csv_header(header, expected_columns, exact=False):
    if header is None:
        return ["CSV schema has no header row."]

    errors = []
    if any(not column.strip() for column in header):
        errors.append("CSV schema contains an empty column name.")
    if len(set(header)) != len(header):
        errors.append("CSV schema contains duplicate column names.")
    errors.extend(_header_mismatch(header, expected_columns, exact))
    return errors


def _header_mismatch(header, expected_columns, exact):
    if exact:
        if list(header) != list(expected_columns):
            return [f"CSV schema does not match the expected header: {list(expected_columns)}."]
        return []
    missing = [column for column in expected_columns if column not in header]
    if missing:
        return [f"CSV schema is missing required columns: {missing}."]
    return []


def check_csv_file(csv_path, expected_columns, exact=False):
    """Return the errors of one processed CSV: its header and whether it has data."""
    filename = Path(csv_path).name
    errors = []
    try:
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.reader(csv_file)
            header = next(reader, None)
            for schema_error in validate_csv_header(header, expected_columns, exact):
                errors.append(f"Invalid schema in {filename}: {schema_error}")
            if not has_data_row(reader):
                errors.append(f"No data rows found in {filename}")
    except (OSError, UnicodeError, csv.Error) as error:
        errors.append(f"Could not read {filename}: {error}")
    return errors


def check_monthly_csv_files(directory, months, filename_of, expected_columns, exact=False):
    """Return the errors of an academic year's monthly CSVs in one directory."""
    errors = []
    for year, month in months:
        filename = filename_of(year, month)
        csv_path = Path(directory) / filename
        if not csv_path.is_file():
            errors.append(f"Missing required file: {filename}")
            continue
        errors.extend(check_csv_file(csv_path, expected_columns, exact))
    return errors


def allow_long_fields():
    """Neighborhood polygons are WKT strings far longer than csv's default field limit."""
    csv.field_size_limit(2**31 - 1)
