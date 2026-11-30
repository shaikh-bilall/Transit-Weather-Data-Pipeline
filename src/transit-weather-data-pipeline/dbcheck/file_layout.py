"""Which data/db/ files belong to which table, and which files an academic year needs."""

from collections import defaultdict
from pathlib import Path

from contract.rules import DATABASE_OWNED_TABLES
from contract.table_files import parse_shard_filename, shard_filename, single_filename


def classify_files(db_dir, tables, problems):
    """Return ({table: path}, {table: {(year, month): path}}); report every stray file."""
    singles = {}
    shards = defaultdict(dict)
    for path in sorted(Path(db_dir).iterdir()):
        placement = _placement(path, tables, problems)
        if placement is None:
            continue
        table_name, period = placement
        if period is None:
            singles[table_name] = path
        else:
            shards[table_name][period] = path
    _report_mixed_layouts(singles, shards, problems)
    return singles, shards


def _placement(path, tables, problems):
    """Return (table, period or None) for a valid table file, or None after reporting it."""
    name = path.name
    if path.is_dir():
        problems.add(name, "is a directory; data/db/ holds only table CSVs")
        return None
    shard = parse_shard_filename(name)
    table_name = shard[0] if shard else (name[: -len(".csv")] if name.endswith(".csv") else None)
    if table_name in DATABASE_OWNED_TABLES:
        problems.add(name, f"{table_name} is owned by the database project and must not be written")
        return None
    if table_name not in tables:
        problems.add(name, "is not a table file (<Table>.csv or <Table>-YYYY-MM.csv); the loader ignores it")
        return None
    sharded = tables[table_name].sharded
    if shard and not sharded:
        problems.add(name, f"{table_name} must be a single file, {single_filename(table_name)}")
        return None
    if not shard and sharded:
        problems.add(name, f"{table_name} must be written as monthly shards, {table_name}-YYYY-MM.csv")
        return None
    return table_name, (shard[1], shard[2]) if shard else None


def _report_mixed_layouts(singles, shards, problems):
    for table_name in singles:
        if shards.get(table_name):
            problems.add(single_filename(table_name), "exists together with monthly shards of the same table")


def table_paths(table_name, singles, shards):
    if table_name in singles:
        return [singles[table_name]]
    return [path for _period, path in sorted(shards.get(table_name, {}).items())]


def validation_targets(tables, singles, shards, months, problems):
    """Return [(table, path, period or None)] to validate; report every missing file."""
    targets = []
    for table in tables.values():
        if table.sharded:
            targets.extend(_shard_targets(table, shards, months, problems))
        elif table.name in singles:
            targets.append((table, singles[table.name], None))
        else:
            problems.add(single_filename(table.name), "is missing")
    return targets


def _shard_targets(table, shards, months, problems):
    for period in months:
        path = shards.get(table.name, {}).get(period)
        if path is None:
            problems.add(shard_filename(table.name, *period), "is missing")
        else:
            yield table, path, period
