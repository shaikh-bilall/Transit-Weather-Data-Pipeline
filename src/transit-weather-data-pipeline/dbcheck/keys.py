"""Key values across table files: foreign-key targets and uniqueness across monthly shards.

Key values are kept as short digests, so the keys of a whole year fit in memory.
"""

import csv
import hashlib

from contract.rules import SHARD_DATE_COLUMN
from dbcheck.file_layout import table_paths


def key_digest(values):
    return hashlib.blake2b("\x1f".join(values).encode("utf-8"), digest_size=16).digest()


def read_columns(paths, columns):
    """Return the set of ``columns`` value tuples across files; unreadable files add nothing."""
    values = set()
    for path in paths:
        try:
            values.update(_read_file_columns(path, columns))
        except (OSError, UnicodeError, csv.Error):
            continue
    return values


def _read_file_columns(path, columns):
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None) or []
        if any(c not in header for c in columns):
            return set()
        indexes = [header.index(c) for c in columns]
        return {tuple(row[i] for i in indexes) for row in reader if len(row) == len(header)}


def collect_references(tables, singles, shards):
    """Return {foreign key: referenced key values} from every file of each referenced table."""
    return {
        fk: read_columns(table_paths(fk.table, singles, shards), fk.referenced_columns)
        for table in tables.values()
        for fk in table.foreign_keys
        if fk.table in tables
    }


def cross_shard_keys(table):
    """Keys of a sharded table that must be unique across its shards.

    A key containing Date is already unique across shards once every row is in
    its Date's shard, so only the other keys need checking.
    """
    if not table.sharded:
        return []
    return [key for key in (table.primary_key, *table.unique) if SHARD_DATE_COLUMN not in key]


def other_shard_keys(table, paths_to_skip, singles, shards):
    """Digests of the cross-shard keys in the shards that aren't being validated."""
    result = {}
    for key in cross_shard_keys(table):
        result[key] = set()
        for path in table_paths(table.name, singles, shards):
            if path not in paths_to_skip:
                result[key].update(
                    key_digest(values) for values in read_columns([path], key) if "" not in values
                )
    return result
