"""Environment Canada's bulk climate-data download, shared by the daily and hourly downloaders.

The server names each CSV itself (in Content-Disposition); the cleaners rely on
that name, so a response without a recognizable name is rejected.
"""

import re
import urllib.request
from email.message import Message
from pathlib import Path
from urllib.parse import urlencode

from utils.downloads import save_bytes_atomically, with_retries

BASE_URL = "https://climate.weather.gc.ca/climate_data/bulk_data_e.html"
DEFAULT_STATION_ID = 27174
HOURLY_TIMEFRAME = 1
DAILY_TIMEFRAME = 2


def download_url(year, month, station_id, timeframe):
    params = {
        "format": "csv",
        "stationID": station_id,
        "Year": year,
        "Month": month,
        "Day": 1,
        "timeframe": timeframe,
        "submit": "Download Data",
    }
    return f"{BASE_URL}?{urlencode(params)}"


def source_filename(headers, pattern, kind):
    message = Message()
    message["Content-Disposition"] = headers.get("Content-Disposition", "")
    filename = message.get_filename()
    if (
        not filename
        or Path(filename).name != filename
        or not re.fullmatch(pattern, filename, re.IGNORECASE)
    ):
        raise ValueError(f"The response did not provide a cleaner-compatible {kind} CSV filename.")
    return filename


def _request_csv(url, dest_dir, pattern, kind):
    """Return (destination, content), or (destination, None) when it is already saved."""
    with urllib.request.urlopen(url) as response:
        dest_path = dest_dir / source_filename(response.headers, pattern, kind)
        if dest_path.exists():
            return dest_path, None
        return dest_path, response.read()


def download_csv(url, dest_dir, pattern, kind):
    """Save the server's CSV in ``dest_dir``; return (path, "downloaded" or "skipped")."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        dest_path, content = with_retries(lambda: _request_csv(url, dest_dir, pattern, kind))
    except ValueError as error:
        raise RuntimeError(str(error)) from error
    if content is None:
        return dest_path, "skipped"
    if not content:
        raise RuntimeError("The server returned an empty CSV response.")
    save_bytes_atomically(content, dest_path)
    return dest_path, "downloaded"


def check_station_id(parser, station_id):
    if station_id <= 0:
        parser.error(f"Station ID must be a positive number, got {station_id}.")


def add_station_argument(parser):
    parser.add_argument(
        "--station-id",
        type=int,
        default=DEFAULT_STATION_ID,
        help=f"Environment Canada numeric station ID (default: {DEFAULT_STATION_ID})",
    )
