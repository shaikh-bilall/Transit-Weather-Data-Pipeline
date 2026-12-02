"""Which Winnipeg Transit GTFS archives cover an academic year, and fetching them.

An academic year's stops and routes are the union of the archives around it: the
previous Summer, its Fall and the next Summer, so stops and routes opened or
retired during the year are covered. None marks a season with no published archive.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from utils.downloads import download_file
from utils.paths import GTFS_RAW_DIR
from utils.reporting import report_success

GTFS_ARCHIVE_URL = "https://wtlivewpg.com/Pages/gtfs/{archive}.zip"
GTFS_SEASONS = ("Previous Summer", "Fall", "Next Summer")
GTFS_ARCHIVES = {
    2019: ("2019-06-16", "2019-09-01", "2020-08-02"),
    2020: ("2020-08-02", "2020-09-06", "2021-06-20"),
    2021: ("2021-06-20", "2021-09-05", "2022-06-19"),
    2022: ("2022-06-19", "2022-09-04", "2023-06-18"),
    2023: ("2023-06-18", "2023-09-03", None),
    # Summer 2025 (2025-06-29) is the first feed of the Primary Transit Network
    # overhaul, so it doesn't describe the 2024-2025 network.
    2024: (None, "2024-09-01", None),
}


def gtfs_archives_for(year):
    """Return [(season, archive or None)] for an academic year."""
    if year not in GTFS_ARCHIVES:
        raise ValueError(
            f"No GTFS archives are configured for academic year {year}-{year + 1}; "
            f"known years: {sorted(GTFS_ARCHIVES)}."
        )
    return list(zip(GTFS_SEASONS, GTFS_ARCHIVES[year]))


def gtfs_archive_url(archive):
    return GTFS_ARCHIVE_URL.format(archive=archive)


def gtfs_archive_path(archive, raw_dir=GTFS_RAW_DIR):
    return Path(raw_dir) / f"{archive}.zip"


def download_gtfs_archive(archive, raw_dir=GTFS_RAW_DIR):
    destination = gtfs_archive_path(archive, raw_dir)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        return destination, "skipped"
    download_file(
        gtfs_archive_url(archive), destination, subject=f"downloading {archive}.zip"
    )
    return destination, "downloaded"


def download_gtfs_year(year, operation, raw_dir=GTFS_RAW_DIR):
    """Download every published archive of a year at the same time; return (paths, unpublished seasons).

    Results are reported in season order once all downloads are done; the first
    failed season's error is raised after the others have finished.
    """
    seasons = gtfs_archives_for(year)
    missing = [season for season, archive in seasons if archive is None]
    published = [(season, archive) for season, archive in seasons if archive is not None]
    if not published:
        return [], missing
    with ThreadPoolExecutor(max_workers=len(published)) as pool:
        futures = [
            (season, pool.submit(download_gtfs_archive, archive, raw_dir))
            for season, archive in published
        ]
    paths = []
    for season, future in futures:
        path, status = future.result()
        report_success(operation, f"{path.name} ({season}) " + _status_text(status))
        paths.append(path)
    return paths, missing


def _status_text(status):
    return "is already available." if status == "skipped" else "was downloaded successfully."


def published_gtfs_archives(year, raw_dir=GTFS_RAW_DIR):
    """Return [(archive, zip path)], oldest first; every published archive must be downloaded."""
    archives = [
        (archive, gtfs_archive_path(archive, raw_dir))
        for _season, archive in gtfs_archives_for(year)
        if archive is not None
    ]
    missing = [path.name for _archive, path in archives if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            f"GTFS archives not found in {raw_dir}: {missing}; run the downloader "
            f"for academic year {year}-{year + 1} first."
        )
    return sorted(archives)
