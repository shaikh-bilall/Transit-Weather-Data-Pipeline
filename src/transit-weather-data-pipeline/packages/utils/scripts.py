"""Running one pipeline script from another, as a separate process."""

import subprocess
import sys

from utils.paths import PROJECT_ROOT


def run_script(script, arguments=()):
    """Return the script's exit code; 1 if it could not be started."""
    command = [sys.executable, str(script), *arguments]
    try:
        result = subprocess.run(command, cwd=PROJECT_ROOT)
    except OSError:
        return 1
    return result.returncode


def year_arguments(year):
    return ["--year", str(year)]


def month_arguments(year, month):
    return ["--year", str(year), "--month", str(month)]
