"""Checking that an earlier step's file exists, and finding downloaded files."""

from pathlib import Path


def require_file(path) -> bool:
    path = Path(path)
    return path.parent.is_dir() and path.is_file()


def missing_file_error(path) -> str:
    path = Path(path)
    if not path.parent.is_dir():
        return f"required directory not found: {path.parent} (needed for {path.name})"
    return f"required file not found: {path}"


def matching_files(directory, pattern):
    directory = Path(directory)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.glob(pattern) if path.is_file())
