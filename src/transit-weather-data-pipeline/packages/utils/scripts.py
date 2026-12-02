"""Running pipeline scripts from another script, each as a separate process."""

import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from utils.paths import PROJECT_ROOT

MAX_PARALLEL_DOWNLOADS = 8

_output_lock = threading.Lock()


def _command(script, arguments):
    return [sys.executable, str(script), *arguments]


def run_script(script, arguments=()):
    """Return the script's exit code; 1 if it could not be started."""
    try:
        result = subprocess.run(_command(script, arguments), cwd=PROJECT_ROOT)
    except OSError:
        return 1
    return result.returncode


def _run_script_buffered(script, arguments):
    """Run a script with its output held back, then print it in one piece."""
    try:
        result = subprocess.run(
            _command(script, arguments),
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            errors="replace",
        )
    except OSError:
        return 1
    with _output_lock:
        if result.stdout:
            sys.stdout.write(result.stdout)
            sys.stdout.flush()
        if result.stderr:
            sys.stderr.write(result.stderr)
            sys.stderr.flush()
    return result.returncode


def run_scripts_concurrently(runs, max_workers=MAX_PARALLEL_DOWNLOADS):
    """Run (script, arguments) pairs at the same time; return their exit codes in order.

    Each script's output is printed whole when it finishes, so lines of
    different scripts never interleave.
    """
    runs = list(runs)
    if not runs:
        return []
    with ThreadPoolExecutor(max_workers=min(max_workers, len(runs))) as pool:
        return list(pool.map(lambda run: _run_script_buffered(*run), runs))


def year_arguments(year):
    return ["--year", str(year)]


def month_arguments(year, month):
    return ["--year", str(year), "--month", str(month)]
