"""Validating one table file: its format, then every row."""

import csv

from dbcheck.file_format import check_encoding, check_header
from dbcheck.row_checks import FileContext, build_row_checks


def validate_file(path, table, references, problems, period=None, shared_keys=None, schema_db=None):
    """Validate one table file, adding what is wrong with it to ``problems``.

    ``references`` maps each foreign key to its referenced key values;
    ``shared_keys`` maps a key to the digests seen in other shards and gains this
    file's. ``schema_db`` is an empty database built from schema.sql, which
    evaluates the table's CHECK constraints.
    """
    check_encoding(path, problems)
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = check_header(path, next(reader, None), table, problems)
            if header is None:
                return
            context = FileContext(path.name, table, header, problems)
            checks = build_row_checks(
                context,
                references,
                period,
                shared_keys if shared_keys is not None else {},
                schema_db,
            )
            rows = _check_rows(reader, context, checks)
    except UnicodeDecodeError as error:
        problems.add(path.name, f"is not valid UTF-8 ({error.reason} at byte {error.start})")
        return
    except (OSError, csv.Error) as error:
        problems.add(path.name, f"could not be read: {error}")
        return
    if rows == 0:
        problems.add(path.name, "has no data rows")


def _check_rows(reader, context, checks):
    width = len(context.header)
    rows = 0
    for row in reader:
        rows += 1
        line = reader.line_num
        if len(row) != width:
            context.report(f"has {len(row)} fields instead of {width}", line)
            continue
        for check in checks:
            check.check(row, line)
    return rows
