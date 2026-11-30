"""Matching a source's route destination to one of its route's BusRoute destinations.

The route number is trusted; the destination text is not. A destination is
matched exactly, or else partially: after normalizing, one contains the other as
whole words. It is kept only when exactly one destination of its route matches.
"""

import csv
import re
from collections import Counter
from pathlib import Path

ROUTE_NUMBER_COLUMN = "Route Number"
ROUTE_DESTINATION_COLUMN = "Route Destination"

DESTINATION_EXACT = "exact"
DESTINATION_PARTIAL = "partial"
DESTINATION_AMBIGUOUS = "ambiguous"
DESTINATION_NO_MATCH = "no match"
DESTINATION_NO_ROUTE = "route not in BusRoute"
DESTINATION_KEPT = (DESTINATION_EXACT, DESTINATION_PARTIAL)

_LEADING_TO = re.compile(r"^to\s+")
_NON_WORD = re.compile(r"[^0-9a-z]+")


def normalize_destination(text):
    """Normalize a destination for comparison ("To St. Mary's & Dakota" -> "st mary s and dakota")."""
    text = _LEADING_TO.sub("", text.strip().lower())
    text = _NON_WORD.sub(" ", text.replace("&", " and "))
    return " ".join("centre" if word == "center" else word for word in text.split())


def _contains_words(outer, inner):
    return bool(inner) and f" {inner} " in f" {outer} "


def _partial_matches(destination, candidates):
    normalized = normalize_destination(destination)
    return sorted(
        candidate
        for candidate in candidates
        if _contains_words(normalize_destination(candidate), normalized)
        or _contains_words(normalized, normalize_destination(candidate))
    )


def match_destination(destination, candidates):
    """Return (rule, matched destination or None)."""
    if destination in candidates:
        return DESTINATION_EXACT, destination
    matches = _partial_matches(destination, candidates)
    if len(matches) == 1:
        return DESTINATION_PARTIAL, matches[0]
    return (DESTINATION_AMBIGUOUS if matches else DESTINATION_NO_MATCH), None


def match_route_destination(route_number, destination, destinations_by_route):
    candidates = destinations_by_route.get(route_number)
    if not candidates:
        return DESTINATION_NO_ROUTE, None
    return match_destination(destination, candidates)


def load_route_destinations(routes_csv):
    """Return {Route Number: {Route Destination}} from a processed routes file."""
    routes_csv = Path(routes_csv)
    if not routes_csv.is_file():
        raise FileNotFoundError(f"Routes file not found: {routes_csv}.")
    destinations = {}
    with routes_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        _require_route_columns(routes_csv, reader.fieldnames)
        for row in reader:
            destinations.setdefault(row[ROUTE_NUMBER_COLUMN], set()).add(
                row[ROUTE_DESTINATION_COLUMN]
            )
    return destinations


def _require_route_columns(routes_csv, fieldnames):
    missing = [
        column
        for column in (ROUTE_NUMBER_COLUMN, ROUTE_DESTINATION_COLUMN)
        if column not in (fieldnames or [])
    ]
    if missing:
        raise ValueError(f"{routes_csv.name} is missing columns: {missing}.")


class DestinationMatcher:
    """Matches each distinct (route, destination) once and counts the rows that used it."""

    def __init__(self, destinations_by_route):
        self.destinations_by_route = destinations_by_route
        self.results = {}
        self.rows = Counter()

    def match(self, route_number, destination):
        key = (route_number, destination)
        if key not in self.results:
            self.results[key] = match_route_destination(
                route_number, destination, self.destinations_by_route
            )
        self.rows[key] += 1
        return self.results[key]

    def report_rows(self):
        return [
            (route, source, matched or "", rule, self.rows[(route, source)])
            for (route, source), (rule, matched) in sorted(self.results.items())
        ]

    def discarded(self):
        """Return [(route, destination, rule, rows)], most rows first."""
        found = [
            (route, source, rule, self.rows[(route, source)])
            for (route, source), (rule, _matched) in self.results.items()
            if rule not in DESTINATION_KEPT
        ]
        return sorted(found, key=lambda item: (-item[3], item[:3]))


def describe_discarded(discarded, limit=10):
    """Summarize [(route, destination, rule, rows)], most rows first."""
    parts = [
        f"{route} {destination!r} x{rows} ({rule})"
        for route, destination, rule, rows in discarded[:limit]
    ]
    if len(discarded) > limit:
        parts.append(f"{len(discarded) - limit} more pair(s)")
    return "; ".join(parts)
