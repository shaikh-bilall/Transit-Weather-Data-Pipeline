"""Extracting GTFS text files from archives and unioning their rows across archives.

When several archives list the same key, the newest archive's row wins.
"""

import csv
import zipfile
from pathlib import Path

GTFS_SOURCE_COLUMN = "Source Archive"


def extract_gtfs_file(zip_path, member_name, staging_dir):
    """Extract one GTFS file as <stem>-<archive>.txt; return its path."""
    zip_path = Path(zip_path)
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    destination = staging_dir / f"{Path(member_name).stem}-{zip_path.stem}.txt"
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            destination.write_bytes(archive.read(_find_member(archive, member_name, zip_path)))
    except zipfile.BadZipFile as error:
        raise ValueError(f"{zip_path.name} is not a valid ZIP file.") from error
    return destination


def _find_member(archive, member_name, zip_path):
    for info in archive.infolist():
        if not info.is_dir() and Path(info.filename).name == member_name:
            return info
    raise FileNotFoundError(f"No {member_name} in {zip_path.name}.")


def gtfs_column_name(field, rename_map):
    return rename_map.get(field, field.replace("_", " ").title())


def union_gtfs_records(sources, key_fields, columns_to_drop, rename_map):
    """Union [(archive, fieldnames, rows)] into (columns, rows sorted by key).

    Archives are named YYYY-MM-DD, so sorting them sorts by date. A column
    missing from an archive is left empty.
    """
    columns = []
    records = {}
    for archive, fieldnames, rows in sorted(sources, key=lambda source: source[0]):
        _require_key_fields(archive, fieldnames, key_fields)
        _add_columns(columns, fieldnames, columns_to_drop, rename_map)
        for row in rows:
            records[tuple(row[field] for field in key_fields)] = _readable_record(
                row, archive, columns_to_drop, rename_map
            )
    return columns + [GTFS_SOURCE_COLUMN], [records[key] for key in sorted(records)]


def _require_key_fields(archive, fieldnames, key_fields):
    missing = [field for field in key_fields if field not in fieldnames]
    if missing:
        raise ValueError(f"GTFS archive {archive} has no {', '.join(missing)} column.")


def _add_columns(columns, fieldnames, columns_to_drop, rename_map):
    for field in fieldnames:
        name = gtfs_column_name(field, rename_map)
        if field not in columns_to_drop and name not in columns:
            columns.append(name)


def _readable_record(row, archive, columns_to_drop, rename_map):
    record = {
        gtfs_column_name(field, rename_map): value
        for field, value in row.items()
        if field not in columns_to_drop
    }
    record[GTFS_SOURCE_COLUMN] = archive
    return record


def write_gtfs_csv(destination, columns, records):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns, restval="", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)
    return len(records)
