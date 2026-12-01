"""Resolve one month of pass-up route labels to BusRoute destinations.

Pass-ups record the bus's sign ("To Polo Park", "Via Dakota"), while BusRoute
holds each route's trip destinations from the academic year's routes. Every
pass-up is written with its original label and how it was resolved; the
PassUp writer decides which ones are loaded.
"""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from utils.filenames import passup_neighborhood_filename, passup_resolved_filename, routes_filename
from utils.months import academic_year_of
from utils.passup_routes import (
    PASSUP_LABEL_COLUMN,
    PASSUP_LOADED_RULES,
    PASSUP_NO_ROUTE,
    PASSUP_RULE_COLUMN,
)
from utils.paths import PASSUP_DIRS, ROUTES_DIRS
from utils.reporting import report_failure, report_success
from utils.route_destinations import (
    ROUTE_DESTINATION_COLUMN,
    ROUTE_NUMBER_COLUMN,
    describe_discarded,
    load_route_destinations,
    match_route_destination,
)

OPERATION = "Pass-up Route Normalizer"
INPUT_DIR = PASSUP_DIRS["processed"]
OUTPUT_DIR = PASSUP_DIRS["processed"]
ROUTES_DIR = ROUTES_DIRS["processed"]
ADDED_COLUMNS = (PASSUP_LABEL_COLUMN, PASSUP_RULE_COLUMN)
LOADED_RULES = PASSUP_LOADED_RULES


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Match pass-up route labels to BusRoute destinations for one month."
    )
    parser.add_argument("--year", type=int, required=True, help="Calendar year")
    parser.add_argument(
        "--month", type=int, choices=range(1, 13), required=True, help="Calendar month"
    )
    parser.add_argument(
        "--academic-year",
        type=int,
        help="Starting year of the academic year whose routes are the candidates "
        "(default: derived from --year and --month)",
    )
    return parser.parse_args(args)


def input_filename(year, month):
    return passup_neighborhood_filename(year, month)


def output_filename(year, month):
    return passup_resolved_filename(year, month)


def resolve(route_number, label, destinations_by_route):
    """Return (rule, destination); the destination is empty unless one was matched."""
    if route_number == "" and label == "":
        return PASSUP_NO_ROUTE, ""
    rule, destination = match_route_destination(route_number, label, destinations_by_route)
    return rule, destination or ""


def _open_passups(source, input_path):
    reader = csv.DictReader(source)
    name = Path(input_path).name
    if reader.fieldnames is None:
        raise ValueError(f"{name} has no header row.")
    for column in (ROUTE_NUMBER_COLUMN, ROUTE_DESTINATION_COLUMN):
        if column not in reader.fieldnames:
            raise ValueError(f"{name} is missing column {column!r}.")
    fieldnames = [c for c in reader.fieldnames if c not in ADDED_COLUMNS] + list(ADDED_COLUMNS)
    return reader, fieldnames


def _resolve_rows(reader, writer, destinations_by_route, rules, discarded):
    for row in reader:
        route_number = row[ROUTE_NUMBER_COLUMN]
        label = row[ROUTE_DESTINATION_COLUMN]
        rule, destination = resolve(route_number, label, destinations_by_route)
        rules[rule] += 1
        if rule not in LOADED_RULES:
            discarded[(route_number, label, rule)] += 1
        row[ROUTE_DESTINATION_COLUMN] = destination
        row[PASSUP_LABEL_COLUMN] = label
        row[PASSUP_RULE_COLUMN] = rule
        writer.writerow(row)


def normalize_passups(input_path, output_path, destinations_by_route):
    """Write the resolved file atomically; return (rule counts, {(route, label, rule): rows not loaded})."""
    rules = Counter()
    discarded = Counter()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(f".{output_path.name}.partial")
    with open(input_path, "r", encoding="utf-8-sig", newline="") as source:
        reader, fieldnames = _open_passups(source, input_path)
        try:
            with open(temporary, "w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=fieldnames, lineterminator="\n")
                writer.writeheader()
                _resolve_rows(reader, writer, destinations_by_route, rules, discarded)
            temporary.replace(output_path)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    return rules, discarded


def describe_result(output_path, routes_csv, rules, discarded):
    summary = ", ".join(f"{rule} {count}" for rule, count in sorted(rules.items()))
    message = f"{output_path.name} was written successfully ({summary})."
    if discarded:
        pairs = sorted(
            ((route, label, rule, rows) for (route, label, rule), rows in discarded.items()),
            key=lambda item: (-item[3], item[:3]),
        )
        message += (
            f" {sum(discarded.values())} pass-up(s) whose label matches no single "
            f"{routes_csv.name} destination will not be loaded: {describe_discarded(pairs)}."
        )
    return message


def main(args=None):
    config = parse_args(args)
    academic_year = config.academic_year
    if academic_year is None:
        academic_year = academic_year_of(config.year, config.month)

    input_path = INPUT_DIR / input_filename(config.year, config.month)
    output_path = OUTPUT_DIR / output_filename(config.year, config.month)
    routes_csv = ROUTES_DIR / routes_filename(academic_year)
    try:
        if not input_path.is_file():
            raise FileNotFoundError(f"Pass-up input file not found: {input_path}.")
        destinations = load_route_destinations(routes_csv)
        rules, discarded = normalize_passups(input_path, output_path, destinations)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure(OPERATION, error)
        sys.exit(1)
    report_success(OPERATION, describe_result(output_path, routes_csv, rules, discarded))


if __name__ == "__main__":
    main()
