"""A table file's encoding, line endings and header."""

from contract.rules import BOM, DATABASE_OWNED_COLUMNS

READ_CHUNK_BYTES = 1 << 22


def check_encoding(path, problems):
    with open(path, "rb") as handle:
        if handle.read(len(BOM.encode())) == BOM.encode():
            problems.add(path.name, "starts with a UTF-8 byte-order mark")
        handle.seek(0)
        while chunk := handle.read(READ_CHUNK_BYTES):
            if b"\r" in chunk:
                problems.add(path.name, "contains carriage returns; line endings must be \\n")
                break


def check_header(path, header, table, problems):
    """Return the file's column order, or None (after reporting why) if it can't be used."""
    if header is None:
        problems.add(path.name, "has no header row")
        return None
    header = [column.lstrip(BOM) for column in header]
    expected = list(table.csv_columns)
    owned = [c for c in header if c in DATABASE_OWNED_COLUMNS.get(table.name, ())]
    unknown = [c for c in header if c not in expected and c not in owned]
    missing = [c for c in expected if c not in header]
    duplicates = sorted({c for c in header if header.count(c) > 1})
    reasons = [
        (owned, f"has {owned}, which the database fills itself"),
        (unknown, f"has columns not in schema.sql {table.name}: {unknown}"),
        (missing, f"is missing {table.name} columns {missing}"),
        (duplicates, f"repeats columns {duplicates}"),
    ]
    usable = True
    for found, reason in reasons:
        if found:
            problems.add(path.name, reason)
            usable = False
    return header if usable else None
