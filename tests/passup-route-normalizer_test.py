"""Tests for the pass-up route label normalizer."""

import csv
import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from db_support import load_script, write_csv

normalizer = load_script("merger/passup-route-normalizer.py")

DESTINATIONS = {
    "24": {"City Hall", "Unicity"},
    "55": {"University of Winnipeg via Meadowood", "University of Winnipeg via Dakota"},
    "BLUE": {"Downtown", "St. Norbert"},
}
PASSUP_HEADER = ["Pass-Up ID", "Pass-Up Type", "Date", "Time", "Route Number", "Route Name",
                 "Route Destination", "Longitude", "Latitude", "Neighborhood Name"]
ROUTES_HEADER = ["Route Number", "Route Destination", "Source Archive"]


def passup(passup_id, route, label):
    return [passup_id, "Full Bus Pass-Up", "09/06/2023", "07:34:55 AM", route, "", label, "-97.15", "49.88", "X"]


class TestResolve(TestCase):
    def test_no_route_at_all_is_kept_without_a_destination(self):
        self.assertEqual(normalizer.resolve("", "", DESTINATIONS), ("no route", ""))

    def test_matched_label_gets_the_bus_route_destination(self):
        self.assertEqual(normalizer.resolve("BLUE", "To Downtown", DESTINATIONS), ("partial", "Downtown"))

    def test_unmatched_label_has_no_destination(self):
        self.assertEqual(normalizer.resolve("24", "To Downtown", DESTINATIONS), ("no match", ""))
        self.assertEqual(normalizer.resolve("55", "To University of Winnipeg", DESTINATIONS), ("ambiguous", ""))

    def test_loaded_rules(self):
        self.assertEqual(normalizer.LOADED_RULES, ("exact", "partial", "no route"))


class TestFiles(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_output_keeps_the_label_and_records_the_rule(self):
        source = self.root / "in.csv"
        write_csv(source, PASSUP_HEADER, [
            passup("1", "BLUE", "To Downtown"),
            passup("2", "24", "To Downtown"),
            passup("3", "", ""),
            passup("4", "S401", "School Charter"),
        ])
        output = self.root / "out" / "resolved.csv"
        rules, discarded = normalizer.normalize_passups(source, output, DESTINATIONS)

        with open(output, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([r["Route Destination"] for r in rows], ["Downtown", "", "", ""])
        self.assertEqual([r["Pass-Up Route Label"] for r in rows], ["To Downtown", "To Downtown", "", "School Charter"])
        self.assertEqual(
            [r["Route Resolution"] for r in rows],
            ["partial", "no match", "no route", "route not in BusRoute"],
        )
        self.assertEqual(rules, {"partial": 1, "no match": 1, "no route": 1, "route not in BusRoute": 1})
        self.assertEqual(discarded, {
            ("24", "To Downtown", "no match"): 1,
            ("S401", "School Charter", "route not in BusRoute"): 1,
        })
        self.assertEqual([p.name for p in output.parent.iterdir()], ["resolved.csv"])

    def test_main_uses_the_academic_years_routes_and_reports_discards(self):
        routes = self.root / "routes"
        write_csv(routes / "Routes-2023.csv", ROUTES_HEADER, [["24", "Unicity", "a"], ["BLUE", "Downtown", "a"]])
        passups = self.root / "passup"
        write_csv(passups / normalizer.input_filename(2024, 1), PASSUP_HEADER, [
            passup("1", "24", "To Downtown"),
            passup("2", "BLUE", "To Downtown"),
        ])
        output = io.StringIO()
        with (
            mock.patch.object(normalizer, "INPUT_DIR", passups),
            mock.patch.object(normalizer, "OUTPUT_DIR", passups),
            mock.patch.object(normalizer, "ROUTES_DIR", routes),
            redirect_stdout(output),
        ):
            normalizer.main(["--year", "2024", "--month", "1"])
        text = output.getvalue()
        self.assertIn("Pass-up Route Normalizer Success", text)
        self.assertIn("1 pass-up(s)", text)
        self.assertIn("24 'To Downtown' x1 (no match)", text)
        self.assertTrue((passups / normalizer.output_filename(2024, 1)).is_file())

    def test_main_exits_1_without_routes(self):
        write_csv(self.root / normalizer.input_filename(2023, 9), PASSUP_HEADER, [])
        output = io.StringIO()
        with (
            mock.patch.object(normalizer, "INPUT_DIR", self.root),
            mock.patch.object(normalizer, "ROUTES_DIR", self.root / "none"),
            redirect_stdout(output),
            self.assertRaises(SystemExit) as exit_info,
        ):
            normalizer.main(["--year", "2023", "--month", "9"])
        self.assertEqual(exit_info.exception.code, 1)


if __name__ == "__main__":
    import unittest

    unittest.main()
