"""Downloading one file over HTTP, with errors reported in one line."""

import os
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


def download_error(error, subject="downloading", not_found_message=None):
    if isinstance(error, urllib.error.HTTPError):
        if error.code == 404 and not_found_message:
            return RuntimeError(not_found_message)
        return RuntimeError(f"HTTP {error.code} while {subject}: {error.reason}")
    return RuntimeError(f"Network failure: {error.reason}")


def download_file(url, destination, subject="downloading", not_found_message=None):
    try:
        urllib.request.urlretrieve(url, str(destination))
    except urllib.error.URLError as error:
        raise download_error(error, subject, not_found_message) from error


def download_file_atomically(url, destination, subject="downloading"):
    """Download next to ``destination`` first, so an interrupted download leaves no file."""
    destination = Path(destination)
    partial = destination.with_name(destination.name + ".partial")
    try:
        download_file(url, partial, subject)
        partial.replace(destination)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def save_bytes_atomically(content, destination):
    destination = Path(destination)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, prefix=f".{destination.name}.", suffix=".part", delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(content)
        os.replace(temporary_path, destination)
    except OSError as error:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise RuntimeError(f"Could not save {destination.name}: {error}") from error
