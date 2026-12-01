"""StoppedAt: every (route, destination, stop) any month's Performance rows use."""

from pathlib import Path

from contract.table_files import read_header, read_table_rows, single_filename, write_table_csv

STOPPED_AT_COLUMNS = ("RouteNumber", "RouteDestination", "StopNumber")


def read_existing_rows(path, columns):
    path = Path(path)
    if not path.is_file():
        return set()
    header = read_header(path)
    if header is None or tuple(header) != tuple(columns):
        raise ValueError(
            f"{path.name} has header {header}; expected {list(columns)}. "
            "Remove it and rewrite every month."
        )
    return {tuple(row) for _line, row in read_table_rows(path)}


def merge_stopped_at(output_dir, stopped_at, fk_filter):
    """Add this month's rows to StoppedAt.csv; return its row count."""
    path = Path(output_dir) / single_filename("StoppedAt")
    rows = read_existing_rows(path, STOPPED_AT_COLUMNS) | set(stopped_at)
    return write_table_csv(path, STOPPED_AT_COLUMNS, fk_filter.filter(sorted(rows)))
