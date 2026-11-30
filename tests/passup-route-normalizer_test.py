"""Tests for the pass-up route label normalizer."""

import csv
import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from db_support import MONTHS, load_script, write_csv

normalizer = load_script("merger/passup-route-normalizer.py")

# Route 11 serves stop A (west) toward Polo Park, stop B (east) toward
# St. Charles and "St. Charles via"; stop C is served by both directions.
STOPS = {"A": (-97.20, 49.88), "B": (-97.10, 49.88), "C": (-97.15, 49.88)}
TRIPLES = {
    ("11", "Polo Park", "A"),
    ("11", "Polo Park", "C"),
    ("11", "St. Charles", "B"),
    ("11", "St. Charles", "C"),
    ("11", "St. Charles via", "B"),
    ("BLUE", "Downtown", "C"),
    ("BLUE", "St. Norbert", "A"),
    ("14", "South St. Vital via Dakota", "A"),
    ("14", "Ferry Road", "B"),
    ("24", "City Hall", "A"),
    ("24", "Unicity", "B"),
    ("15", "Mountain & Fife", "A"),
    ("15", "Mountain and Fife", "A"),
    ("16", "St.Vital Centre", "A"),
    ("16", "Plaza Dr via St. Vital Centre", "B"),
}


def context():
    return normalizer.RouteContext(TRIPLES, STOPS)


def resolve(route, label, lon=None, lat=None, curated=None):
    return normalizer.resolve(route, label, lon, lat, context(), curated or {})


class TestLabelNormalization(TestCase):
    def test_lowercase_and_leading_to(self):
        self.assertEqual(normalizer.normalize_label("To Downtown"), "downtown")
        self.assertEqual(normalizer.normalize_label("to St. Norbert"), "st norbert")

    def test_saint_with_and_without_period(self):
        self.assertEqual(normalizer.normalize_label("St.Charles"), normalizer.normalize_label("St Charles"))

    def test_ampersand_and_and(self):
        self.assertEqual(normalizer.normalize_label("Corydon & Edgeland"), "corydon and edgeland")

    def test_center_and_centre(self):
        self.assertEqual(normalizer.normalize_label("St. Vital Center"), normalizer.normalize_label("St. Vital Centre"))

    def test_punctuation_and_whitespace_collapse(self):
        self.assertEqual(normalizer.normalize_label("  Speers -  Elizabeth "), "speers elizabeth")

    def test_to_only_dropped_at_the_start(self):
        self.assertEqual(normalizer.normalize_label("Via Sinclair to WalMart"), "via sinclair to walmart")
        self.assertEqual(normalizer.normalize_label("Toronto"), "toronto")


class TestTextRules(TestCase):
    def test_exact_match(self):
        self.assertEqual(resolve("BLUE", "To Downtown"), ("Downtown", "exact", "", None))
        self.assertEqual(resolve("BLUE", "to St. Norbert").destination, "St. Norbert")

    def test_containment_label_inside_destination(self):
        result = resolve("14", "Via Dakota")
        self.assertEqual((result.destination, result.rule), ("South St. Vital via Dakota", "containment"))

    def test_containment_destination_inside_label(self):
        result = resolve("24", "Express to Unicity")
        self.assertEqual((result.destination, result.rule), ("Unicity", "containment"))

    def test_containment_is_by_whole_words(self):
        # "st" must not match inside "west" or "plaza dr via st vital centre".
        self.assertEqual(resolve("14", "Ferry").destination, "Ferry Road")
        self.assertEqual(resolve("14", "Road West").rule, "unresolved")

    def test_only_the_same_route_number_is_a_candidate(self):
        result = resolve("24", "To Polo Park")
        self.assertEqual((result.destination, result.rule), ("To Polo Park", "unresolved"))

    def test_downtown_is_not_guessed_for_a_terminus(self):
        result = resolve("24", "To Downtown", -97.2, 49.88)
        self.assertEqual((result.destination, result.rule), ("To Downtown", "unresolved"))


class TestLocationRule(TestCase):
    def test_exact_match_comes_before_containment(self):
        # "st charles" is also contained in "st charles via", but it's exact.
        result = resolve("11", "St Charles", -97.10, 49.881)
        self.assertEqual((result.destination, result.rule), ("St. Charles", "exact"))

    def test_word_order_matters_for_containment(self):
        # "via st charles" contains "st charles" but not "st charles via".
        result = resolve("11", "Via St.Charles", -97.10, 49.881)
        self.assertEqual((result.destination, result.rule), ("St. Charles", "containment"))

    def test_location_picks_the_one_candidate_serving_the_nearest_stop(self):
        result = resolve("16", "Vital Center", -97.20, 49.88)
        # Containment: "vital centre" is in both destinations; stop A serves one.
        self.assertEqual((result.destination, result.rule), ("St.Vital Centre", "location"))
        self.assertEqual(result.nearest_stop, "A")

    def test_location_fails_when_the_nearest_stop_serves_several(self):
        result = resolve("15", "To Mountain and FIFE", -97.20, 49.88)
        self.assertEqual((result.destination, result.rule), ("To Mountain and FIFE", "unresolved"))

    def test_location_is_not_used_without_a_text_match(self):
        result = resolve("14", "To Ellice", -97.10, 49.88)
        self.assertEqual(result.rule, "unresolved")
        self.assertEqual(result.nearest_stop, "B")  # kept for review

    def test_missing_coordinates_skip_location(self):
        self.assertEqual(resolve("16", "Vital Centre").rule, "unresolved")

    def test_distance(self):
        self.assertAlmostEqual(normalizer.distance_m(-97.0, 49.0, -97.0, 49.001), 111.2, places=0)


class TestCuratedRule(TestCase):
    def test_curated_mapping_resolves_what_remains(self):
        curated = {("24", "To Downtown"): "City Hall"}
        result = resolve("24", "To Downtown", curated=curated)
        self.assertEqual((result.destination, result.rule), ("City Hall", "curated"))

    def test_curated_does_not_override_a_text_match(self):
        curated = {("BLUE", "To Downtown"): "St. Norbert"}
        self.assertEqual(resolve("BLUE", "To Downtown", curated=curated).rule, "exact")

    def test_curated_target_must_be_served_by_the_route(self):
        curated = {("24", "To Downtown"): "Downtown"}
        self.assertEqual(resolve("24", "To Downtown", curated=curated).rule, "unresolved")

    def test_school_charter_routes_stay_unresolved(self):
        result = resolve("S401", "School Charter")
        self.assertEqual((result.destination, result.rule), ("School Charter", "unresolved"))


class TestMappingFile(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "mapping.csv"

    def tearDown(self):
        self.temp_dir.cleanup()

    def write(self, rows, header=normalizer.MAPPING_COLUMNS):
        with open(self.path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)

    def test_committed_mapping_has_the_expected_header(self):
        self.assertEqual(normalizer.load_curated_mapping(normalizer.PASSUP_ROUTE_MAPPING_CSV), {})

    def test_reads_entries(self):
        self.write([["24", "To Downtown", "City Hall", "Inbound trips end at City Hall"]])
        self.assertEqual(normalizer.load_curated_mapping(self.path), {("24", "To Downtown"): "City Hall"})

    def test_justification_is_required(self):
        self.write([["24", "To Downtown", "City Hall", ""]])
        with self.assertRaises(ValueError):
            normalizer.load_curated_mapping(self.path)

    def test_conflicting_entries_are_rejected(self):
        self.write([["24", "To Downtown", "City Hall", "a"], ["24", "To Downtown", "Unicity", "b"]])
        with self.assertRaises(ValueError):
            normalizer.load_curated_mapping(self.path)

    def test_wrong_header_is_rejected(self):
        self.write([], header=("Route", "Label", "Destination"))
        with self.assertRaises(ValueError):
            normalizer.load_curated_mapping(self.path)

    def test_missing_file_is_empty(self):
        self.assertEqual(normalizer.load_curated_mapping(self.path), {})


PASSUP_HEADER = ["Pass-Up ID", "Pass-Up Type", "Date", "Time", "Route Number", "Route Name",
                 "Route Destination", "Longitude", "Latitude", "Neighborhood Name"]


class TestFiles(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_route_stops(self, months=MONTHS):
        for year, month in months:
            write_csv(
                self.root / "staging" / normalizer.route_stops_filename(year, month),
                normalizer.ROUTE_STOPS_COLUMNS,
                [[r, d, s] for r, d, s in sorted(TRIPLES)],
            )

    def test_route_stops_of_the_academic_year(self):
        self.write_route_stops()
        self.assertEqual(normalizer.load_route_stops(self.root / "staging", 2023), TRIPLES)

    def test_missing_month_of_route_stops_is_an_error(self):
        self.write_route_stops(MONTHS[:-1])
        with self.assertRaises(FileNotFoundError) as caught:
            normalizer.load_route_stops(self.root / "staging", 2023)
        self.assertIn("Route-Stops-2024-04.csv", str(caught.exception))

    def test_academic_year_of(self):
        self.assertEqual(normalizer.academic_year_of(2023, 9), 2023)
        self.assertEqual(normalizer.academic_year_of(2024, 4), 2023)

    def test_output_keeps_the_label_and_records_the_rule(self):
        source = self.root / "in.csv"
        write_csv(source, PASSUP_HEADER, [
            ["1", "Full Bus Pass-Up", "09/06/2023", "07:34:55 AM", "BLUE", "", "To Downtown", "-97.15", "49.88", "X"],
            ["2", "Full Bus Pass-Up", "09/06/2023", "07:35:55 AM", "24", "", "To Downtown", "-97.20", "49.88", "X"],
            ["3", "Full Bus Pass-Up", "09/06/2023", "07:36:55 AM", "", "", "", "-97.20", "49.88", ""],
        ])
        output = self.root / "out" / "resolved.csv"
        rules, unresolved = normalizer.normalize_passups(source, output, context(), {})

        with open(output, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([r["Route Destination"] for r in rows], ["Downtown", "To Downtown", ""])
        self.assertEqual([r["Pass-Up Route Label"] for r in rows], ["To Downtown", "To Downtown", ""])
        self.assertEqual([r["Route Resolution"] for r in rows], ["exact", "unresolved", "no route"])
        self.assertEqual(rows[1]["Nearest Route Stop"], "A")
        self.assertEqual(rows[1]["Nearest Route Stop Distance (m)"], "0")
        self.assertEqual(rules, {"exact": 1, "unresolved": 1, "no route": 1})
        self.assertEqual(unresolved, {("24", "To Downtown"): 1})
        self.assertEqual([p.name for p in output.parent.iterdir()], ["resolved.csv"])

    def test_main_exits_2_and_reports_unresolved_labels(self):
        self.write_route_stops()
        stops = self.root / "stops" / "Stops-With-Neighborhoods-2023.csv"
        write_csv(stops, ["Stop Number", "Stop Name", "Neighborhood Name", "Longitude", "Latitude"],
                  [[s, "x", "N", lon, lat] for s, (lon, lat) in STOPS.items()])
        passups = self.root / "passup"
        write_csv(passups / normalizer.input_filename(2023, 9), PASSUP_HEADER, [
            ["1", "Full Bus Pass-Up", "09/06/2023", "07:34:55 AM", "24", "", "To Downtown", "-97.20", "49.88", "X"],
            ["2", "Full Bus Pass-Up", "09/06/2023", "07:34:55 AM", "S401", "", "School Charter", "-97.20", "49.88", "X"],
        ])
        output = io.StringIO()
        with (
            mock.patch.object(normalizer, "INPUT_DIR", passups),
            mock.patch.object(normalizer, "OUTPUT_DIR", passups),
            mock.patch.object(normalizer, "ROUTE_STOPS_DIR", self.root / "staging"),
            mock.patch.object(normalizer, "STOPS_DIR", stops.parent),
            redirect_stdout(output),
            self.assertRaises(SystemExit) as exit_info,
        ):
            normalizer.main(["--year", "2023", "--month", "9"])
        self.assertEqual(exit_info.exception.code, normalizer.UNRESOLVED_EXIT_CODE)
        text = output.getvalue()
        self.assertIn("Pass-up Route Normalizer Failure", text)
        self.assertIn("24 'To Downtown' x1", text)
        self.assertIn("S401 'School Charter' x1, route not in this year's BusRoute", text)
        self.assertTrue((passups / normalizer.output_filename(2023, 9)).is_file())

    def test_main_exits_1_without_route_stops(self):
        output = io.StringIO()
        with (
            mock.patch.object(normalizer, "INPUT_DIR", self.root),
            mock.patch.object(normalizer, "ROUTE_STOPS_DIR", self.root / "none"),
            redirect_stdout(output),
            self.assertRaises(SystemExit) as exit_info,
        ):
            normalizer.main(["--year", "2023", "--month", "9"])
        self.assertEqual(exit_info.exception.code, 1)


if __name__ == "__main__":
    import unittest

    unittest.main()
