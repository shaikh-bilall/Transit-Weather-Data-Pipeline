"""Tests for matching a destination to a BusRoute destination of its route (utils)."""

import tempfile
from pathlib import Path
from unittest import TestCase

from db_support import write_csv
from utils import route_destinations

DESTINATIONS = {
    "11": {"Polo Park", "St. Charles", "St. Charles via"},
    "14": {"South St. Vital via Dakota", "Ferry Road"},
    "15": {"Mountain & Fife", "Mountain and Fife"},
    "24": {"City Hall", "Unicity"},
    "55": {"University of Winnipeg via Meadowood", "University of Winnipeg via Dakota"},
    "BLUE": {"Downtown", "St. Norbert"},
}


def match(route, destination):
    return route_destinations.match_route_destination(route, destination, DESTINATIONS)


class TestNormalization(TestCase):
    def test_lowercase_and_leading_to(self):
        self.assertEqual(route_destinations.normalize_destination("To Downtown"), "downtown")
        self.assertEqual(route_destinations.normalize_destination("to St. Norbert"), "st norbert")

    def test_saint_with_and_without_period(self):
        self.assertEqual(route_destinations.normalize_destination("St.Charles"), route_destinations.normalize_destination("St Charles"))

    def test_ampersand_and_and(self):
        self.assertEqual(route_destinations.normalize_destination("Corydon & Edgeland"), "corydon and edgeland")

    def test_center_and_centre(self):
        self.assertEqual(route_destinations.normalize_destination("St. Vital Center"), route_destinations.normalize_destination("St. Vital Centre"))

    def test_punctuation_and_whitespace_collapse(self):
        self.assertEqual(route_destinations.normalize_destination("  Speers -  Elizabeth "), "speers elizabeth")

    def test_to_only_dropped_at_the_start(self):
        self.assertEqual(route_destinations.normalize_destination("Via Sinclair to WalMart"), "via sinclair to walmart")
        self.assertEqual(route_destinations.normalize_destination("Toronto"), "toronto")


class TestMatching(TestCase):
    def test_exact_match(self):
        self.assertEqual(match("24", "Unicity"), ("exact", "Unicity"))

    def test_exact_comes_before_partial(self):
        # "St. Charles" is also contained in "St. Charles via".
        self.assertEqual(match("11", "St. Charles"), ("exact", "St. Charles"))

    def test_normalized_equality_is_a_partial_match(self):
        self.assertEqual(match("BLUE", "To Downtown"), ("partial", "Downtown"))
        self.assertEqual(match("BLUE", "to St. Norbert"), ("partial", "St. Norbert"))

    def test_label_inside_destination(self):
        self.assertEqual(match("14", "Via Dakota"), ("partial", "South St. Vital via Dakota"))

    def test_destination_inside_label(self):
        self.assertEqual(match("24", "Express to Unicity"), ("partial", "Unicity"))

    def test_whole_words_only(self):
        self.assertEqual(match("14", "Ferry"), ("partial", "Ferry Road"))
        self.assertEqual(match("14", "Road West"), ("no match", None))

    def test_several_matches_are_ambiguous(self):
        self.assertEqual(match("55", "University of Winnipeg"), ("ambiguous", None))
        self.assertEqual(match("15", "To Mountain and FIFE"), ("ambiguous", None))

    def test_only_the_same_route_number_is_a_candidate(self):
        self.assertEqual(match("24", "To Polo Park"), ("no match", None))

    def test_a_place_that_is_not_a_destination_does_not_match(self):
        self.assertEqual(match("24", "To Downtown"), ("no match", None))

    def test_route_not_in_bus_route(self):
        self.assertEqual(match("S401", "School Charter"), ("route not in BusRoute", None))

    def test_only_exact_and_partial_are_kept(self):
        self.assertEqual(route_destinations.DESTINATION_KEPT, ("exact", "partial"))


class TestLoad(TestCase):
    def test_loads_destinations_by_route(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "Routes-2023.csv"
            write_csv(path, ["Route Number", "Route Destination", "Source Archive"], [
                ["24", "Unicity", "a"], ["24", "City Hall", "a"], ["BLUE", "Downtown", "a"],
            ])
            self.assertEqual(
                route_destinations.load_route_destinations(path),
                {"24": {"Unicity", "City Hall"}, "BLUE": {"Downtown"}},
            )

    def test_missing_file_or_column_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "Routes-2023.csv"
            with self.assertRaises(FileNotFoundError):
                route_destinations.load_route_destinations(path)
            write_csv(path, ["Route Number"], [["24"]])
            with self.assertRaises(ValueError):
                route_destinations.load_route_destinations(path)


if __name__ == "__main__":
    import unittest

    unittest.main()
