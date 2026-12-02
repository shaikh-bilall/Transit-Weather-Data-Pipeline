"""Running pipeline scripts from another script, each as a separate process.

A script's own output is held back: the calling script reports one line per
thing it produces, and a failed step contributes the reason its script gave.
"""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from utils.paths import PROJECT_ROOT
from utils.reporting import failure_reason

MAX_PARALLEL_DOWNLOADS = 8


def run_script(script, arguments=()):
    """Return None if the script succeeded, otherwise the reason it failed."""
    try:
        result = subprocess.run(
            [sys.executable, str(script), *arguments],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            errors="replace",
        )
    except OSError as error:
        return f"could not start {script.name}: {error}"
    if result.returncode == 0:
        return None
    return failure_reason(result.stdout, result.stderr, result.returncode)


def run_scripts_concurrently(runs, max_workers=MAX_PARALLEL_DOWNLOADS):
    """Run (script, arguments) pairs at the same time; return run_script's result for each, in order."""
    runs = list(runs)
    if not runs:
        return []
    with ThreadPoolExecutor(max_workers=min(max_workers, len(runs))) as pool:
        return list(pool.map(lambda run: run_script(*run), runs))


def step_failure(step, reason):
    """Name a failed step as "<step>: <reason>", or None when it succeeded."""
    return None if reason is None else f"{step}: {reason}"


def first_failure(steps):
    """Run the steps (callables returning None or a failure) in order; return the first failure."""
    for step in steps:
        failure = step()
        if failure is not None:
            return failure
    return None


def year_arguments(year):
    return ["--year", str(year)]


def month_arguments(year, month):
    return ["--year", str(year), "--month", str(month)]
