"""Match pass-up route labels to BusRoute destinations for one month.

Pass-ups record the bus's sign ("To Polo Park", "Via Dakota"); BusRoute holds
each route's trip destinations ("Polo Park", "South St. Vital via Dakota") from
the academic year's data/processed/routes/Routes-<Year>.csv. The route number
is the solid ground: a label is only matched to a destination of the same
route (utils.match_destination), exactly or by exactly one partial match.

Every pass-up is written to PassUp-<Mon>-<YYYY>-Route-Resolved.csv with its
original label and how it was matched. The PassUp writer keeps the matched rows
and the rows with no route at all, and discards the rest (no match, several
matches, or a route not in BusRoute), so every foreign key holds.
"""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils import (
    MONTH_ABBR,
    PASSUP_DIRS,
    PASSUP_LABEL_COLUMN,
    PASSUP_LOADED_RULES,
    PASSUP_NO_ROUTE,
    PASSUP_RULE_COLUMN,
    ROUTES_DIRS,
    academic_year_of,
    load_route_destinations,
    match_route_destination,
    report_failure,
    report_success,
    routes_filename,
)

INPUT_DIR = PASSUP_DIRS["processed"]
OUTPUT_DIR = PASSUP_DIRS["processed"]
ROUTES_DIR = ROUTES_DIRS["processed"]

ROUTE_NUMBER_COLUMN = "Route Number"
ROUTE_DESTINATION_COLUMN = "Route Destination"
LABEL_COLUMN = PASSUP_LABEL_COLUMN
RULE_COLUMN = PASSUP_RULE_COLUMN
ADDED_COLUMNS = (LABEL_COLUMN, RULE_COLUMN)
NO_ROUTE = PASSUP_NO_ROUTE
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
    return f"PassUp-{MONTH_ABBR[month]}-{year}-by-Neighborhood.csv"


def output_filename(year, month):
    return f"PassUp-{MONTH_ABBR[month]}-{year}-Route-Resolved.csv"


def resolve(route_number, label, destinations_by_route):
    """Return (rule, destination); the destination is empty unless the row is loaded."""
    if route_number == "" and label == "":
        return NO_ROUTE, ""
    rule, destination = match_route_destination(route_number, label, destinations_by_route)
    return rule, destination or ""


def normalize_passups(input_path, output_path, destinations_by_route):
    """Write the resolved file; return (rule counts, discarded (route, label, rule) counts)."""
    rules = Counter()
    discarded = Counter()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(input_path, "r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError(f"{Path(input_path).name} has no header row.")
        for column in (ROUTE_NUMBER_COLUMN, ROUTE_DESTINATION_COLUMN):
            if column not in reader.fieldnames:
                raise ValueError(f"{Path(input_path).name} is missing column {column!r}.")
        fieldnames = [c for c in reader.fieldnames if c not in ADDED_COLUMNS]
        fieldnames += list(ADDED_COLUMNS)
        temporary = output_path.with_name(f".{output_path.name}.partial")
        try:
            with open(temporary, "w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=fieldnames, lineterminator="\n")
                writer.writeheader()
                for row in reader:
                    route_number = row[ROUTE_NUMBER_COLUMN]
                    label = row[ROUTE_DESTINATION_COLUMN]
                    rule, destination = resolve(route_number, label, destinations_by_route)
                    rules[rule] += 1
                    if rule not in LOADED_RULES:
                        discarded[(route_number, label, rule)] += 1
                    row[ROUTE_DESTINATION_COLUMN] = destination
                    row[LABEL_COLUMN] = label
                    row[RULE_COLUMN] = rule
                    writer.writerow(row)
            temporary.replace(output_path)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    return rules, discarded


def describe_discarded(discarded, limit=10):
    items = sorted(discarded.items(), key=lambda item: (-item[1], item[0]))
    parts = [f"{route} {label!r} x{count} ({rule})" for (route, label, rule), count in items[:limit]]
    if len(items) > limit:
        parts.append(f"{len(items) - limit} more pair(s)")
    return "; ".join(parts)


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
        report_failure("Pass-up Route Normalizer", error)
        sys.exit(1)

    summary = ", ".join(f"{rule} {count}" for rule, count in sorted(rules.items()))
    message = f"{output_path.name} was written successfully ({summary})."
    if discarded:
        message += (
            f" {sum(discarded.values())} pass-up(s) whose label matches no single "
            f"{routes_csv.name} destination will not be loaded: {describe_discarded(discarded)}."
        )
    report_success("Pass-up Route Normalizer", message)


if __name__ == "__main__":
    main()
