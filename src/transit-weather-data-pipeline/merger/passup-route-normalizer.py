"""Resolve pass-up route labels to BusRoute destinations for one month.

Pass-ups use sign-style labels ("To Downtown", "Via Dakota") while the on-time
data, and therefore BusRoute, uses trip destinations ("Downtown", "South St.
Vital via Dakota"). The route number is the solid ground: a label is only ever
resolved to a destination of the same route, by the first rule that gives
exactly one destination:

1. exact       the normalized label equals one normalized destination;
2. containment the normalized label is contained in one destination, or one
               destination is contained in the label (whole words);
3. location    rules 1-2 left several destinations: keep the ones that serve
               the stop nearest the pass-up among the stops the route serves;
4. curated     the committed (RouteNumber, label) mapping, with justification.

Nothing is ever set to NULL. A label that no rule resolves keeps its original
text, is marked "unresolved", and is reported (exit code 2); the data/db/
validator then fails on its BusRoute reference until the user decides.

The destinations and stops are those of the same academic year's Performance
data (data/staging/db/Route-Stops-YYYY-MM.csv), with that year's stop locations
(data/processed/stops/Stops-With-Neighborhoods-<Year>.csv), so the result
doesn't depend on which other years are loaded. The original label is kept in the output.
"""

import argparse
import csv
import math
import re
import sys
from collections import Counter, defaultdict, namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils import (
    DB_DIRS,
    MONTH_ABBR,
    PASSUP_DIRS,
    PASSUP_ROUTE_MAPPING_CSV,
    STOPS_DIRS,
    merged_stops_filename,
    report_failure,
    report_success,
)

INPUT_DIR = PASSUP_DIRS["processed"]
OUTPUT_DIR = PASSUP_DIRS["processed"]
ROUTE_STOPS_DIR = DB_DIRS["staging"]
STOPS_DIR = STOPS_DIRS["processed"]

ROUTE_NUMBER_COLUMN = "Route Number"
ROUTE_DESTINATION_COLUMN = "Route Destination"
LONGITUDE_COLUMN = "Longitude"
LATITUDE_COLUMN = "Latitude"
LABEL_COLUMN = "Pass-Up Route Label"
RULE_COLUMN = "Route Resolution"
NEAREST_STOP_COLUMN = "Nearest Route Stop"
NEAREST_DISTANCE_COLUMN = "Nearest Route Stop Distance (m)"
ADDED_COLUMNS = (LABEL_COLUMN, RULE_COLUMN, NEAREST_STOP_COLUMN, NEAREST_DISTANCE_COLUMN)
NO_ROUTE = "no route"

MAPPING_COLUMNS = ("RouteNumber", "PassUpLabel", "RouteDestination", "Justification")
ROUTE_STOPS_COLUMNS = ("RouteNumber", "RouteDestination", "StopNumber")

EXACT, CONTAINMENT, LOCATION, CURATED, UNRESOLVED = (
    "exact",
    "containment",
    "location",
    "curated",
    "unresolved",
)

EARTH_RADIUS_M = 6_371_000.0

# Exit code when the output was written but some labels remain unresolved
# (1 means nothing was written).
UNRESOLVED_EXIT_CODE = 2


def parse_args(args=None):
    parser = argparse.ArgumentParser(
        description="Resolve pass-up route labels to BusRoute destinations for one month."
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


def academic_year_of(year, month):
    return year if month >= 9 else year - 1


def academic_year_months(year):
    return [(year, month) for month in range(9, 13)] + [
        (year + 1, month) for month in range(1, 5)
    ]


def input_filename(year, month):
    return f"PassUp-{MONTH_ABBR[month]}-{year}-by-Neighborhood.csv"


def output_filename(year, month):
    return f"PassUp-{MONTH_ABBR[month]}-{year}-Route-Resolved.csv"


def route_stops_filename(year, month):
    return f"Route-Stops-{year:04d}-{month:02d}.csv"


# --------------------------------------------------------------------- text rules

_LEADING_TO = re.compile(r"^to\s+")
_NON_WORD = re.compile(r"[^0-9a-z]+")


def normalize_label(text):
    """Normalize a label or destination for comparison (rule 1)."""
    text = text.strip().lower()
    text = _LEADING_TO.sub("", text)
    text = text.replace("&", " and ")
    text = _NON_WORD.sub(" ", text)  # "st." -> "st", punctuation -> space
    words = ["centre" if word == "center" else word for word in text.split()]
    return " ".join(words)


def _contains(outer, inner):
    """Whether ``inner``'s words appear consecutively in ``outer``."""
    return bool(inner) and f" {inner} " in f" {outer} "


def text_matches(label, destinations):
    """Return (rule, destinations) from rules 1-2, or (None, ()) if none match."""
    normalized = normalize_label(label)
    by_normal = [(d, normalize_label(d)) for d in destinations]

    exact = tuple(d for d, n in by_normal if n == normalized)
    if exact:
        return EXACT, exact

    contained = tuple(
        d for d, n in by_normal if _contains(n, normalized) or _contains(normalized, n)
    )
    if contained:
        return CONTAINMENT, contained
    return None, ()


# ---------------------------------------------------------------- route context


class RouteContext:
    """The destinations and stops each route served in an academic year."""

    def __init__(self, route_stops, stop_coordinates):
        self.destinations = defaultdict(set)
        self.stops_by_route = defaultdict(set)
        self.destinations_at_stop = defaultdict(set)
        for route_number, destination, stop_number in route_stops:
            self.destinations[route_number].add(destination)
            self.stops_by_route[route_number].add(stop_number)
            self.destinations_at_stop[(route_number, stop_number)].add(destination)
        self.stop_coordinates = dict(stop_coordinates)

    def route_destinations(self, route_number):
        return sorted(self.destinations.get(route_number, ()))

    def nearest_stop(self, route_number, longitude, latitude):
        """Return (stop, metres) of the route's nearest stop with coordinates."""
        best = None
        for stop in self.stops_by_route.get(route_number, ()):
            coordinates = self.stop_coordinates.get(stop)
            if coordinates is None:
                continue
            distance = distance_m(longitude, latitude, *coordinates)
            if best is None or (distance, stop) < (best[1], best[0]):
                best = (stop, distance)
        return best


def distance_m(lon1, lat1, lon2, lat2):
    """Equirectangular distance in metres (accurate at city scale)."""
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return EARTH_RADIUS_M * math.hypot(x, y)


Resolution = namedtuple("Resolution", "destination rule nearest_stop distance_m")


def resolve(route_number, label, longitude, latitude, context, curated):
    """Resolve one pass-up's label. Unresolved keeps the label; never empty."""
    nearest = None
    if longitude is not None and latitude is not None:
        nearest = context.nearest_stop(route_number, longitude, latitude)
    stop, distance = nearest if nearest is not None else ("", None)

    destinations = context.route_destinations(route_number)
    rule, matches = text_matches(label, destinations) if destinations else (None, ())

    if len(matches) == 1:
        return Resolution(matches[0], rule, stop, distance)

    if len(matches) > 1 and nearest is not None:
        served = context.destinations_at_stop[(route_number, stop)]
        remaining = [d for d in matches if d in served]
        if len(remaining) == 1:
            return Resolution(remaining[0], LOCATION, stop, distance)

    # A curated target is used only if the route serves it this academic year.
    mapped = curated.get((route_number, label))
    if mapped is not None and mapped in destinations:
        return Resolution(mapped, CURATED, stop, distance)
    return Resolution(label, UNRESOLVED, stop, distance)


# ------------------------------------------------------------------ file inputs


def load_route_stops(route_stops_dir, academic_year):
    """Read the (route, destination, stop) triples of an academic year."""
    route_stops_dir = Path(route_stops_dir)
    triples = set()
    missing = [
        route_stops_filename(year, month)
        for year, month in academic_year_months(academic_year)
        if not (route_stops_dir / route_stops_filename(year, month)).is_file()
    ]
    if missing:
        raise FileNotFoundError(
            f"Route/stop lists missing in {route_stops_dir}: {missing}. Every month's "
            "Performance shard of the academic year must be written first."
        )
    for year, month in academic_year_months(academic_year):
        path = route_stops_dir / route_stops_filename(year, month)
        with open(path, "r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None or any(
                c not in reader.fieldnames for c in ROUTE_STOPS_COLUMNS
            ):
                raise ValueError(f"{path.name} does not have columns {list(ROUTE_STOPS_COLUMNS)}.")
            for row in reader:
                triples.add((row["RouteNumber"], row["RouteDestination"], row["StopNumber"]))
    return triples


def load_stop_coordinates(stops_csv):
    coordinates = {}
    with open(stops_csv, "r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                coordinates[row["Stop Number"]] = (
                    float(row["Longitude"]),
                    float(row["Latitude"]),
                )
            except (TypeError, ValueError):
                continue
    return coordinates


def load_curated_mapping(mapping_csv):
    """Read the curated (RouteNumber, PassUpLabel) -> RouteDestination mapping."""
    mapping_csv = Path(mapping_csv)
    if not mapping_csv.is_file():
        return {}
    curated = {}
    errors = []
    with open(mapping_csv, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or list(reader.fieldnames) != list(MAPPING_COLUMNS):
            raise ValueError(
                f"{mapping_csv.name} must have the header {list(MAPPING_COLUMNS)}."
            )
        for line, row in enumerate(reader, start=2):
            key = (row["RouteNumber"], row["PassUpLabel"])
            if not all(row[c].strip() for c in MAPPING_COLUMNS):
                errors.append(f"line {line}: every column, including Justification, is required")
                continue
            if key in curated and curated[key] != row["RouteDestination"]:
                errors.append(f"line {line}: {key} is mapped twice")
                continue
            curated[key] = row["RouteDestination"]
    if errors:
        raise ValueError(f"{mapping_csv.name}: {'; '.join(errors)}.")
    return curated


def _coordinate(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def normalize_passups(input_path, output_path, context, curated):
    """Write the resolved file; return (rule counts, unresolved (route, label) counts)."""
    rules = Counter()
    unresolved = Counter()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(input_path, "r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError(f"{Path(input_path).name} has no header row.")
        for column in (ROUTE_NUMBER_COLUMN, ROUTE_DESTINATION_COLUMN, LONGITUDE_COLUMN, LATITUDE_COLUMN):
            if column not in reader.fieldnames:
                raise ValueError(f"{Path(input_path).name} is missing column {column!r}.")
        fieldnames = [c for c in reader.fieldnames if c not in ADDED_COLUMNS]
        fieldnames += list(ADDED_COLUMNS)
        temporary = output_path.with_name(f".{output_path.name}.partial")
        with open(temporary, "w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            for row in reader:
                route_number = row[ROUTE_NUMBER_COLUMN]
                label = row[ROUTE_DESTINATION_COLUMN]
                if route_number == "" and label == "":
                    result = Resolution("", NO_ROUTE, "", None)
                else:
                    result = resolve(
                        route_number,
                        label,
                        _coordinate(row[LONGITUDE_COLUMN]),
                        _coordinate(row[LATITUDE_COLUMN]),
                        context,
                        curated,
                    )
                rules[result.rule] += 1
                if result.rule == UNRESOLVED:
                    unresolved[(route_number, label)] += 1
                row[ROUTE_DESTINATION_COLUMN] = result.destination
                row[LABEL_COLUMN] = label
                row[RULE_COLUMN] = result.rule
                row[NEAREST_STOP_COLUMN] = result.nearest_stop
                row[NEAREST_DISTANCE_COLUMN] = (
                    "" if result.distance_m is None else f"{result.distance_m:.0f}"
                )
                writer.writerow(row)
        temporary.replace(output_path)
    return rules, unresolved


def describe_unresolved(unresolved, context):
    parts = []
    for (route_number, label), count in sorted(
        unresolved.items(), key=lambda item: (-item[1], item[0])
    ):
        reason = "" if context.route_destinations(route_number) else ", route not in this year's BusRoute"
        parts.append(f"{route_number} {label!r} x{count}{reason}")
    return parts


def main(args=None):
    config = parse_args(args)
    academic_year = config.academic_year
    if academic_year is None:
        academic_year = academic_year_of(config.year, config.month)

    input_path = INPUT_DIR / input_filename(config.year, config.month)
    output_path = OUTPUT_DIR / output_filename(config.year, config.month)
    stops_csv = STOPS_DIR / merged_stops_filename(academic_year)
    try:
        if not input_path.is_file():
            raise FileNotFoundError(f"Pass-up input file not found: {input_path}.")
        if not stops_csv.is_file():
            raise FileNotFoundError(f"Stops input file not found: {stops_csv}.")
        triples = load_route_stops(ROUTE_STOPS_DIR, academic_year)
        context = RouteContext(triples, load_stop_coordinates(stops_csv))
        curated = load_curated_mapping(PASSUP_ROUTE_MAPPING_CSV)
        rules, unresolved = normalize_passups(input_path, output_path, context, curated)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        report_failure("Pass-up Route Normalizer", error)
        sys.exit(1)

    summary = ", ".join(f"{rule} {count}" for rule, count in sorted(rules.items()))
    if unresolved:
        report_failure(
            "Pass-up Route Normalizer",
            f"{output_path.name}: {sum(unresolved.values())} pass-up(s) have a route "
            f"label no rule resolves ({summary}). Unresolved: "
            + "; ".join(describe_unresolved(unresolved, context))
            + f". Add justified entries to {PASSUP_ROUTE_MAPPING_CSV.name} after review.",
        )
        sys.exit(UNRESOLVED_EXIT_CODE)

    report_success(
        "Pass-up Route Normalizer",
        f"{output_path.name} was written successfully ({summary}).",
    )


if __name__ == "__main__":
    main()
