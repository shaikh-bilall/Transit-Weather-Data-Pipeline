"""Downloading one file over HTTP, retrying rejected requests, with errors reported in one line."""

import http.client
import os
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

MAX_ATTEMPTS = 5
RETRY_DELAYS_SECONDS = (2, 4, 8, 16)  # wait before attempts 2, 3, 4 and 5

# A dropped connection, a timeout or an error response may succeed on a later attempt.
RETRYABLE_ERRORS = (urllib.error.URLError, ConnectionError, TimeoutError, http.client.HTTPException)


def wait_before_retry(seconds):
    time.sleep(seconds)


def download_error(error, subject="downloading", not_found_message=None, attempts=1):
    tried = f" (gave up after {attempts} attempts)" if attempts > 1 else ""
    if isinstance(error, urllib.error.HTTPError):
        if error.code == 404 and not_found_message:
            return RuntimeError(not_found_message)
        return RuntimeError(f"HTTP {error.code} while {subject}: {error.reason}{tried}")
    reason = getattr(error, "reason", None) or error
    return RuntimeError(f"Network failure: {reason}{tried}")


def is_missing(error):
    """A 404 means the file isn't published; asking again won't change that."""
    return isinstance(error, urllib.error.HTTPError) and error.code == 404


def with_retries(request, subject="downloading", not_found_message=None):
    """Return ``request()``, trying again after a pause when it is rejected.

    Gives up after MAX_ATTEMPTS attempts, or at once on a 404, raising a
    one-line RuntimeError about the last failure.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return request()
        except RETRYABLE_ERRORS as error:
            if is_missing(error) or attempt == MAX_ATTEMPTS:
                raise download_error(error, subject, not_found_message, attempt) from error
        wait_before_retry(RETRY_DELAYS_SECONDS[attempt - 1])


def download_file(url, destination, subject="downloading", not_found_message=None):
    """Download to ``destination`` through a ``.partial`` file next to it.

    The file only takes its real name once it is complete, so a failed or
    interrupted download never leaves a file that a later run would skip.
    """
    destination = Path(destination)
    partial = destination.with_name(destination.name + ".partial")
    try:
        with_retries(
            lambda: urllib.request.urlretrieve(url, str(partial)), subject, not_found_message
        )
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
