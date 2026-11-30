"""Validating one table file: its format, then every row."""

import csv

from dbcheck.file_format import check_encoding, check_header
from dbcheck.row_checks import FileContext, build_row_checks


def validate_file(
    path, table, references, problems, period=None, shared_keys=None, duplicates=None,
    schema_db=None,
):
    """Validate one table file and return its row count.

    ``references`` maps each foreign key to its referenced key values;
    ``shared_keys`` maps a key to the digests seen in other shards and gains this
    file's; exact duplicate rows are counted in ``duplicates`` by filename.
    ``schema_db`` is an empty database built from schema.sql, which evaluates
    the table's CHECK constraints.
    """
    check_encoding(path, problems)
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = check_header(path, next(reader, None), table, problems)
            if header is None:
                return 0
            context = FileContext(path.name, table, header, problems)
            checks = build_row_checks(
                context,
                references,
                period,
                shared_keys if shared_keys is not None else {},
                duplicates,
                schema_db,
            )
            rows = _check_rows(reader, context, checks)
    except UnicodeDecodeError as error:
        problems.add(path.name, f"is not valid UTF-8 ({error.reason} at byte {error.start})")
        return 0
    except (OSError, csv.Error) as error:
        problems.add(path.name, f"could not be read: {error}")
        return 0
    if rows == 0:
        problems.add(path.name, "has no data rows")
    return rows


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
