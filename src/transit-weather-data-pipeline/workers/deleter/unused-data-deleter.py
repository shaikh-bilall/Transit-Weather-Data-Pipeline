#!/usr/bin/env python3
"""Delete every file under data/ except data/db/.

Raw downloads, staging files and processed datasets are only steps towards the
database tables, which are the pipeline's result. Re-exporting a year downloads,
stages and processes its files again.

Nothing checks that the data was validated first: validate after downloading,
then delete. Links are removed, never followed. A read-only file is protected on
purpose by whoever set it, so it is reported, never forced. A read-only folder
is not: Windows (and OneDrive) set that flag on folders for display purposes, but
it still blocks removing them, so it is cleared.
"""

import os
import shutil
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.paths import DATA_DIR, DB_DIRS
from utils.reporting import report_failure, report_success

OPERATION = "Unused Data Deleter"
KEPT_DIRS = (DB_DIRS["processed"],)


def unused_entries(data_dir=DATA_DIR, kept_dirs=KEPT_DIRS):
    """Return the entries directly under data/ that aren't kept, sorted by name."""
    data_dir = Path(data_dir).absolute()
    kept = set()
    for path in kept_dirs:
        path = Path(path).absolute()
        if path.parent != data_dir:
            raise ValueError(f"Kept directory {path} is not directly under {data_dir}.")
        kept.add(path.name)
    if not data_dir.is_dir():
        return []
    return sorted(
        (entry for entry in data_dir.iterdir() if entry.name not in kept),
        key=lambda entry: entry.name,
    )


def _is_plain_file(entry):
    return entry.is_symlink() or not entry.is_dir()


def measure(entry):
    """Return (files, bytes) under an entry."""
    if _is_plain_file(entry):
        return 1, entry.lstat().st_size
    files = size = 0
    for root, _dirs, names in os.walk(entry, followlinks=False):
        for name in names:
            files += 1
            size += Path(root, name).lstat().st_size
    return files, size


def _remove_read_only_folder(function, path, error):
    """Retry a folder removal that failed only because the folder is read-only."""
    attributes = getattr(os.lstat(path), "st_file_attributes", 0)
    if function is not os.rmdir or not attributes & stat.FILE_ATTRIBUTE_READONLY:
        raise error
    os.chmod(path, stat.S_IWRITE, follow_symlinks=False)
    os.rmdir(path)


def delete_entry(entry):
    if _is_plain_file(entry):
        entry.unlink()
    else:
        shutil.rmtree(entry, onexc=_remove_read_only_folder)


def delete_unused_data(data_dir=DATA_DIR, kept_dirs=KEPT_DIRS):
    """Return (deleted names, files, bytes, failures)."""
    deleted = []
    failures = []
    files = size = 0
    for entry in unused_entries(data_dir, kept_dirs):
        try:
            entry_files, entry_size = measure(entry)
            delete_entry(entry)
        except OSError as error:
            failures.append(f"{entry.name}: {error}")
            continue
        deleted.append(entry.name)
        files += entry_files
        size += entry_size
    return deleted, files, size, failures


def describe_size(size):
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024


def describe_deleted(deleted, files, size):
    if not deleted:
        return "nothing to delete"
    return (
        f"deleted {files} file(s), {describe_size(size)}, from "
        + ", ".join(f"data/{name}" for name in deleted)
    )


def main():
    try:
        deleted, files, size, failures = delete_unused_data()
    except (OSError, ValueError) as error:
        report_failure(OPERATION, error)
        return 1
    summary = describe_deleted(deleted, files, size)
    if failures:
        report_failure(OPERATION, f"{summary}; could not delete: {'; '.join(failures)}.")
        return 1
    kept = " and ".join(f"data/{Path(path).name}/" for path in KEPT_DIRS)
    report_success(OPERATION, f"{summary}; {kept} kept.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
