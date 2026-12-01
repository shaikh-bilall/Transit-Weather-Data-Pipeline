"""Write one month of Performance to data/db/, and extend StoppedAt with it.

Each row's route destination is matched to one BusRoute destination of the same
route, from the academic year's processed routes; a row with no single match is
discarded. A matched row whose stop or hour isn't in data/db/ is dropped, so
BusStop and the month's TimeAndWeather must be written first. Every source
(route, destination) pair and how it was matched is kept in data/staging/db/.

Source rows that differ only in Row ID become identical Performance rows; the
database drops those duplicates when it loads them.
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from contract.foreign_keys import foreign_key_filter
from contract.schema import load_schema
from contract.table_files import shard_filename, write_table_csv
from contract.tables import check_mapping
from contract.values import hour_of, month_prefix, normalize_time
from dbwrite.stopped_at import STOPPED_AT_COLUMNS, merge_stopped_at
from utils.cli import calendar_month_parser
from utils.filenames import performance_destinations_filename, routes_filename, transit_filename
from utils.months import academic_year_of
from utils.paths import DB_DIRS, DB_SCHEMA_SQL, ROUTES_DIRS, TRANSIT_DIRS
from utils.reporting import report_failure, report_success
from utils.route_destinations import (
    DESTINATION_KEPT,
    DestinationMatcher,
    describe_discarded,
    load_route_destinations,
)

OPERATION = "Database Transit Writer"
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
DESTINATIONS_COLUMNS = ("RouteNumber", "SourceDestination", "RouteDestination", "Match", "Rows")
READ_BUFFER_BYTES = 1024 * 1024


def parse_args(args=None):
    parser = calendar_month_parser(
        "Write one month of Performance and extend StoppedAt in data/db/.", schema=True
    )
    return parser.parse_args(args)


def input_filename(year, month):
    return transit_filename(year, month)


def check_tables(tables):
    check_mapping(tables["Performance"], PERFORMANCE_COLUMNS)
    check_mapping(tables["StoppedAt"], STOPPED_AT_COLUMNS)


def read_source_rows(input_path):
    """Yield (line, {source column: value}) for every row of the processed transit file."""
    name = Path(input_path).name
    with open(input_path, "r", encoding="utf-8-sig", newline="", buffering=READ_BUFFER_BYTES) as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None:
            raise ValueError(f"{name} has no header row.")
        header = [column.strip() for column in header]
        missing = [c for c in SOURCE_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}.")
        positions = {column: header.index(column) for column in SOURCE_COLUMNS}
        for row in reader:
            yield reader.line_num, {column: row[i] for column, i in positions.items()}


def performance_row(source, destination, scheduled_time):
    return (
        source[ROUTE_NUMBER_COLUMN],
        destination,
        source[STOP_COLUMN],
        source[DATE_COLUMN],
        hour_of(scheduled_time),
        scheduled_time,
        source[DEVIATION_COLUMN],
    )


def _require_month(input_path, line, scheduled_date, prefix):
    if not scheduled_date.startswith(prefix):
        raise ValueError(
            f"{Path(input_path).name} line {line}: Scheduled Date "
            f"{scheduled_date!r} is not a YYYY-MM-DD date in {prefix[:-1]}."
        )


def iter_performance(input_path, year, month, matcher, fk_filter, stopped_at, stats):
    """Yield the month's Performance rows; collect their StoppedAt rows and counts."""
    prefix = month_prefix(year, month)
    for line, source in read_source_rows(input_path):
        _require_month(input_path, line, source[DATE_COLUMN], prefix)
        scheduled_time = normalize_time(source[TIME_COLUMN])
        rule, destination = matcher.match(source[ROUTE_NUMBER_COLUMN], source[ROUTE_DESTINATION_COLUMN])
        if rule not in DESTINATION_KEPT:
            stats["discarded"] += 1
            continue
        performance = performance_row(source, destination, scheduled_time)
        if not fk_filter.keep(performance):
            continue
        stopped_at.add(performance[:3])
        stats["written"] += 1
        yield performance


def write_transit_month(
    year,
    month,
    schema_path=DB_SCHEMA_SQL,
    input_dir=INPUT_DIR,
    output_dir=OUTPUT_DIR,
    staging_dir=STAGING_DIR,
    routes_csv=None,
):
    """Return a summary of what was written, discarded and dropped."""
    tables = load_schema(schema_path)
    check_tables(tables)
    output_dir = Path(output_dir)
    # StoppedAt is built from the Performance rows that are kept, so that key always holds.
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
        iter_performance(input_path, year, month, matcher, performance_filter, stopped_at, stats),
    )
    destinations_path = Path(staging_dir) / performance_destinations_filename(year, month)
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


def describe_result(stats):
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
    return summary + "."


def main(args=None):
    config = parse_args(args)
    try:
        stats = write_transit_month(config.year, config.month, schema_path=config.schema)
    except (OSError, ValueError, KeyError, IndexError, csv.Error) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, describe_result(stats))


if __name__ == "__main__":
    main()
