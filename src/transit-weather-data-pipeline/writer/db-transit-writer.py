"""Write one month of Performance, and extend BusRoute and StoppedAt, in data/db/.

Streams data/processed/transit/Transit-<Month>-<YYYY>.csv into
data/db/Performance-YYYY-MM.csv, one row per source row. Source rows that differ
only in Row ID are identical in Performance; the database project drops those
duplicates when it loads them.

BusRoute is the month's distinct (route, destination) pairs, named from the
academic year's data/processed/routes/Routes-<Year>.csv: its Route Long Name,
or its Route Number when the long name is empty (BLUE). StoppedAt is the month's
distinct (route, destination, stop). Both are merged into data/db/, keeping the
rows of every month already written, and the month's (route, destination, stop)
list is kept in data/staging/db/Route-Stops-YYYY-MM.csv for route resolution.
"""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from db_contract import (
    check_mapping,
    hour_of,
    load_schema,
    normalize_time,
    read_table_rows,
    shard_filename,
    single_filename,
    write_table_csv,
)
from utils import (
    DB_DIRS,
    DB_SCHEMA_SQL,
    MONTH_FULL,
    ROUTES_DIRS,
    academic_year_of,
    routes_filename,
    TRANSIT_DIRS,
    report_failure,
    report_success,
)

INPUT_DIR = TRANSIT_DIRS["processed"]
ROUTES_DIR = ROUTES_DIRS["processed"]
OUTPUT_DIR = DB_DIRS["processed"]
STAGING_DIR = DB_DIRS["staging"]

STOP_COLUMN = "Stop Number"
ROUTE_NUMBER_COLUMN = "Route Number"
ROUTE_DESTINATION_COLUMN = "Route Destination"
DATE_COLUMN = "Scheduled Date"
TIME_COLUMN = "Scheduled Time"
DEVIATION_COLUMN = "Deviation"
SOURCE_COLUMNS = (
    STOP_COLUMN,
    ROUTE_NUMBER_COLUMN,
    ROUTE_DESTINATION_COLUMN,
    DATE_COLUMN,
    TIME_COLUMN,
    DEVIATION_COLUMN,
)
ROUTE_ID_COLUMN = "Route Number"
ROUTE_LONG_NAME_COLUMN = "Route Long Name"

PERFORMANCE_COLUMNS = (
    "RouteNumber",
    "RouteDestination",
    "StopNumber",
    "Date",
    "Time",
    "ScheduledTime",
    "Deviation",
)
BUS_ROUTE_COLUMNS = ("RouteNumber", "RouteDestination", "RouteName")
STOPPED_AT_COLUMNS = ("RouteNumber", "RouteDestination", "StopNumber")
ROUTE_STOPS_COLUMNS = STOPPED_AT_COLUMNS


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Write one month of Performance and extend BusRoute/StoppedAt in data/db/."
    )
    parser.add_argument("--year", type=int, required=True, help="Calendar year")
    parser.add_argument(
        "--month", type=int, choices=range(1, 13), required=True, help="Calendar month"
    )
    parser.add_argument("--schema", type=Path, default=DB_SCHEMA_SQL)
    return parser.parse_args(args)


def input_filename(year, month):
    return f"Transit-{MONTH_FULL[month]}-{year}.csv"


def route_stops_filename(year, month):
    return f"Route-Stops-{year:04d}-{month:02d}.csv"


def check_tables(tables):
    """Fail if schema.sql no longer matches what this writer produces."""
    check_mapping(tables["Performance"], PERFORMANCE_COLUMNS)
    check_mapping(tables["BusRoute"], BUS_ROUTE_COLUMNS)
    check_mapping(tables["StoppedAt"], STOPPED_AT_COLUMNS)


def load_route_names(routes_csv):
    """Return {Route Number: Route Long Name} from the processed GTFS routes."""
    routes_csv = Path(routes_csv)
    if not routes_csv.is_file():
        raise FileNotFoundError(f"Routes input file not found: {routes_csv}.")
    with open(routes_csv, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [
            c for c in (ROUTE_ID_COLUMN, ROUTE_LONG_NAME_COLUMN)
            if c not in (reader.fieldnames or [])
        ]
        if missing:
            raise ValueError(f"{routes_csv.name} is missing columns: {missing}.")
        # A route without a long name (BLUE) is named by its Route Number (the
        # GTFS route_id, which in Winnipeg Transit's GTFS is its short name).
        return {
            row[ROUTE_ID_COLUMN]: row[ROUTE_LONG_NAME_COLUMN].strip() or row[ROUTE_ID_COLUMN]
            for row in reader
        }


def iter_performance(input_path, year, month, route_stops, stats):
    """Yield the month's Performance rows, one per source row."""
    month_prefix = f"{year:04d}-{month:02d}-"
    with open(
        input_path, "r", encoding="utf-8-sig", newline="", buffering=1024 * 1024
    ) as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None:
            raise ValueError(f"{Path(input_path).name} has no header row.")
        header = [column.strip() for column in header]
        missing = [c for c in SOURCE_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"{Path(input_path).name} is missing columns: {missing}.")
        (
            stop_index,
            route_index,
            destination_index,
            date_index,
            time_index,
            deviation_index,
        ) = (header.index(c) for c in SOURCE_COLUMNS)

        for row in reader:
            scheduled_date = row[date_index]
            if not scheduled_date.startswith(month_prefix):
                raise ValueError(
                    f"{Path(input_path).name} line {reader.line_num}: Scheduled Date "
                    f"{scheduled_date!r} is not a YYYY-MM-DD date in {month_prefix[:-1]}."
                )
            scheduled_time = normalize_time(row[time_index])
            route_number = row[route_index]
            destination = row[destination_index]
            stop_number = row[stop_index]
            route_stops.add((route_number, destination, stop_number))
            stats["written"] += 1
            yield (
                route_number,
                destination,
                stop_number,
                scheduled_date,
                hour_of(scheduled_time),
                scheduled_time,
                row[deviation_index],
            )


def read_existing(path, columns):
    """Return the rows of an existing data/db/ single-file table, or none."""
    path = Path(path)
    if not path.is_file():
        return set()
    with open(path, "r", encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle), None)
    if header is None or tuple(header) != tuple(columns):
        raise ValueError(
            f"{path.name} has header {header}; expected {list(columns)}. "
            "Remove it and rewrite every month."
        )
    return {tuple(row) for _line, row in read_table_rows(path)}


def merge_routes(output_dir, route_stops, route_names):
    """Extend BusRoute.csv and StoppedAt.csv.

    Returns (route numbers with no name in the routes file, name conflicts, counts).
    """
    output_dir = Path(output_dir)
    bus_route_path = output_dir / single_filename("BusRoute")
    stopped_at_path = output_dir / single_filename("StoppedAt")

    pairs = {(r, d) for r, d, _s in route_stops}
    unnamed = sorted({r for r, _d in pairs if not route_names.get(r, "").strip()})
    routes = read_existing(bus_route_path, BUS_ROUTE_COLUMNS)
    # A route missing from the routes file gets an empty RouteName, which the
    # validator reports as a NOT NULL failure; no name is invented.
    routes |= {(r, d, route_names.get(r, "")) for r, d in pairs}
    stopped_at = read_existing(stopped_at_path, STOPPED_AT_COLUMNS)
    stopped_at |= set(route_stops)

    names = {}
    for route_number, destination, name in routes:
        names.setdefault((route_number, destination), set()).add(name)
    conflicts = {pair: sorted(n) for pair, n in names.items() if len(n) > 1}

    # A pair with two names is written twice; the validator reports it as a
    # duplicate primary key rather than the writer choosing a name.
    write_table_csv(bus_route_path, BUS_ROUTE_COLUMNS, sorted(routes))
    write_table_csv(stopped_at_path, STOPPED_AT_COLUMNS, sorted(stopped_at))
    return unnamed, conflicts, len(routes), len(stopped_at)


def write_transit_month(
    year,
    month,
    schema_path=DB_SCHEMA_SQL,
    input_dir=INPUT_DIR,
    output_dir=OUTPUT_DIR,
    staging_dir=STAGING_DIR,
    routes_csv=None,
):
    """Write one month; return a summary dict."""
    check_tables(load_schema(schema_path))
    if routes_csv is None:
        routes_csv = ROUTES_DIR / routes_filename(academic_year_of(year, month))
    route_names = load_route_names(routes_csv)
    input_path = Path(input_dir) / input_filename(year, month)
    if not input_path.is_file():
        raise FileNotFoundError(f"Transit input file not found: {input_path}.")

    stats = {"written": 0}
    route_stops = set()
    output_dir = Path(output_dir)
    performance_path = output_dir / shard_filename("Performance", year, month)
    write_table_csv(
        performance_path,
        PERFORMANCE_COLUMNS,
        iter_performance(input_path, year, month, route_stops, stats),
    )
    write_table_csv(
        Path(staging_dir) / route_stops_filename(year, month),
        ROUTE_STOPS_COLUMNS,
        sorted(route_stops),
    )
    unnamed, conflicts, route_count, stopped_at_count = merge_routes(
        output_dir, route_stops, route_names
    )
    stats.update(
        file=performance_path.name,
        routes_file=Path(routes_csv).name,
        unnamed=unnamed,
        conflicts=conflicts,
        routes=route_count,
        stopped_at=stopped_at_count,
    )
    return stats


def main(args=None):
    config = parse_args(args)
    try:
        stats = write_transit_month(config.year, config.month, schema_path=config.schema)
    except (OSError, ValueError, KeyError, IndexError, csv.Error) as error:
        report_failure("Database Transit Writer", error)
        sys.exit(1)

    summary = (
        f"{stats['file']} ({stats['written']} rows), BusRoute.csv "
        f"({stats['routes']} rows), StoppedAt.csv ({stats['stopped_at']} rows)"
    )
    problems = []
    if stats["unnamed"]:
        problems.append(
            f"route numbers with no Route Long Name in {stats['routes_file']}: "
            + ", ".join(stats["unnamed"])
        )
    if stats["conflicts"]:
        problems.append(
            "route/destination pairs with more than one RouteName: "
            + "; ".join(
                f"{r} {d!r}: {names}" for (r, d), names in sorted(stats["conflicts"].items())
            )
        )
    if problems:
        report_failure("Database Transit Writer", f"{summary}: {'; '.join(problems)}.")
        sys.exit(1)

    report_success("Database Transit Writer", f"{summary} were written successfully.")


if __name__ == "__main__":
    main()
