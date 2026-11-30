"""Write one month of Performance, and extend StoppedAt, in data/db/.

Streams data/processed/transit/Transit-<Month>-<YYYY>.csv into
data/db/Performance-YYYY-MM.csv. Each row's (Route Number, Route Destination)
is matched to a BusRoute destination of the same route, from the academic
year's data/processed/routes/Routes-<Year>.csv (utils.match_destination): an
exact match, or else exactly one partial match. A matched row is written with
the BusRoute destination; a row that matches no destination, or several, or
whose route isn't in BusRoute, is discarded.

A matched row is then checked against every other foreign key of schema.sql
(db_contract.ForeignKeyFilter): its stop must be in data/db/BusStop.csv and its
hour in the month's data/db/TimeAndWeather shard, so both are written first.
A row that fails a key is dropped.

Every source (route, destination) pair, the destination it was matched to, the
rule and its row count are kept in data/staging/db/Performance-Destinations-
YYYY-MM.csv. StoppedAt is the kept rows' distinct (route, destination, stop), merged into
data/db/StoppedAt.csv with the rows of every month already written. The merged
rows are checked against StoppedAt's own foreign keys too.

Source rows that differ only in Row ID are identical in Performance; the
database project drops those duplicates when it loads them.
"""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils import load_db_contract

load_db_contract()  # registers contract/db-contract.py as db_contract

from db_contract import (
    check_mapping,
    foreign_key_filter,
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
    DESTINATION_KEPT,
    MONTH_FULL,
    ROUTES_DIRS,
    TRANSIT_DIRS,
    academic_year_of,
    load_route_destinations,
    match_route_destination,
    report_failure,
    report_success,
    routes_filename,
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

PERFORMANCE_COLUMNS = (
    "RouteNumber",
    "RouteDestination",
    "StopNumber",
    "Date",
    "Time",
    "ScheduledTime",
    "Deviation",
)
STOPPED_AT_COLUMNS = ("RouteNumber", "RouteDestination", "StopNumber")
DESTINATIONS_COLUMNS = ("RouteNumber", "SourceDestination", "RouteDestination", "Match", "Rows")


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Write one month of Performance and extend StoppedAt in data/db/."
    )
    parser.add_argument("--year", type=int, required=True, help="Calendar year")
    parser.add_argument(
        "--month", type=int, choices=range(1, 13), required=True, help="Calendar month"
    )
    parser.add_argument("--schema", type=Path, default=DB_SCHEMA_SQL)
    return parser.parse_args(args)


def input_filename(year, month):
    return f"Transit-{MONTH_FULL[month]}-{year}.csv"


def destinations_filename(year, month):
    return f"Performance-Destinations-{year:04d}-{month:02d}.csv"


def check_tables(tables):
    """Fail if schema.sql no longer matches what this writer produces."""
    check_mapping(tables["Performance"], PERFORMANCE_COLUMNS)
    check_mapping(tables["StoppedAt"], STOPPED_AT_COLUMNS)


class DestinationMatcher:
    """Matches each distinct (route, destination) once and counts its rows."""

    def __init__(self, destinations_by_route):
        self.destinations_by_route = destinations_by_route
        self.results = {}
        self.rows = Counter()

    def match(self, route_number, destination):
        key = (route_number, destination)
        result = self.results.get(key)
        if result is None:
            result = match_route_destination(route_number, destination, self.destinations_by_route)
            self.results[key] = result
        self.rows[key] += 1
        return result

    def report_rows(self):
        return [
            (route, source, matched or "", rule, self.rows[(route, source)])
            for (route, source), (rule, matched) in sorted(self.results.items())
        ]

    def discarded(self):
        """Return [(route, destination, rule, rows)] of the discarded pairs, most rows first."""
        found = [
            (route, source, rule, self.rows[(route, source)])
            for (route, source), (rule, _matched) in self.results.items()
            if rule not in DESTINATION_KEPT
        ]
        return sorted(found, key=lambda item: (-item[3], item[:3]))


def iter_performance(input_path, year, month, matcher, fk_filter, stopped_at, stats):
    """Yield the month's Performance rows that match BusRoute and pass ``fk_filter``."""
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
            rule, destination = matcher.match(route_number, row[destination_index])
            if rule not in DESTINATION_KEPT:
                stats["discarded"] += 1
                continue
            stop_number = row[stop_index]
            performance = (
                route_number,
                destination,
                stop_number,
                scheduled_date,
                hour_of(scheduled_time),
                scheduled_time,
                row[deviation_index],
            )
            if not fk_filter.keep(performance):
                continue
            stopped_at.add((route_number, destination, stop_number))
            stats["written"] += 1
            yield performance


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


def merge_stopped_at(output_dir, stopped_at, fk_filter):
    """Extend StoppedAt.csv with the rows that pass ``fk_filter``; return its row count."""
    path = Path(output_dir) / single_filename("StoppedAt")
    rows = read_existing(path, STOPPED_AT_COLUMNS) | set(stopped_at)
    return write_table_csv(path, STOPPED_AT_COLUMNS, fk_filter.filter(sorted(rows)))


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
    tables = load_schema(schema_path)
    check_tables(tables)
    output_dir = Path(output_dir)
    # StoppedAt is built from the kept Performance rows, so that key holds by construction.
    performance_filter = foreign_key_filter(
        tables, "Performance", output_dir, year, month, derived=("StoppedAt",)
    )
    stopped_at_filter = foreign_key_filter(tables, "StoppedAt", output_dir)
    if routes_csv is None:
        routes_csv = ROUTES_DIR / routes_filename(academic_year_of(year, month))
    matcher = DestinationMatcher(load_route_destinations(routes_csv))
    input_path = Path(input_dir) / input_filename(year, month)
    if not input_path.is_file():
        raise FileNotFoundError(f"Transit input file not found: {input_path}.")

    stats = {"written": 0, "discarded": 0}
    stopped_at = set()
    performance_path = output_dir / shard_filename("Performance", year, month)
    write_table_csv(
        performance_path,
        PERFORMANCE_COLUMNS,
        iter_performance(
            input_path, year, month, matcher, performance_filter, stopped_at, stats
        ),
    )
    destinations_path = Path(staging_dir) / destinations_filename(year, month)
    write_table_csv(destinations_path, DESTINATIONS_COLUMNS, matcher.report_rows())
    stats.update(
        file=performance_path.name,
        routes_file=Path(routes_csv).name,
        destinations_file=destinations_path.name,
        discarded_pairs=matcher.discarded(),
        stopped_at=merge_stopped_at(output_dir, stopped_at, stopped_at_filter),
        fk_dropped=performance_filter.dropped_rows,
        fk_dropped_detail=performance_filter.describe(),
        stopped_at_dropped=stopped_at_filter.describe(),
    )
    return stats


def describe_discarded(discarded, limit=10):
    parts = [f"{route} {destination!r} x{rows} ({rule})" for route, destination, rule, rows in discarded[:limit]]
    if len(discarded) > limit:
        parts.append(f"{len(discarded) - limit} more pair(s)")
    return "; ".join(parts)


def main(args=None):
    config = parse_args(args)
    try:
        stats = write_transit_month(config.year, config.month, schema_path=config.schema)
    except (OSError, ValueError, KeyError, IndexError, csv.Error) as error:
        report_failure("Database Transit Writer", error)
        sys.exit(1)

    summary = (
        f"{stats['file']} ({stats['written']} rows) and StoppedAt.csv "
        f"({stats['stopped_at']} rows) were written successfully"
    )
    if stats["discarded"]:
        summary += (
            f"; {stats['discarded']} row(s) whose destination matches no single "
            f"{stats['routes_file']} destination were discarded: "
            f"{describe_discarded(stats['discarded_pairs'])} (see {stats['destinations_file']})"
        )
    if stats.get("fk_dropped"):
        summary += (
            f"; {stats['fk_dropped']} matched row(s) failing a foreign key were dropped: "
            f"{stats['fk_dropped_detail']}"
        )
    if stats.get("stopped_at_dropped"):
        summary += f"; StoppedAt dropped {stats['stopped_at_dropped']}"
    report_success("Database Transit Writer", summary + ".")


if __name__ == "__main__":
    main()
