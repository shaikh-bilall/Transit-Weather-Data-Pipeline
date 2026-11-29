"""Tests for the routes cleaner."""

import importlib.util
import tempfile
from pathlib import Path
from unittest import TestCase

_cleaner_file = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "cleaner"
    / "route-cleaner.py"
)
_spec = importlib.util.spec_from_file_location("route_cleaner", _cleaner_file)
route_cleaner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(route_cleaner)


class TestRoutesCleaner(TestCase):
    def test_drops_route_display_columns_and_preserves_other_columns(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "staging" / "Routes.csv"
            output_dir = root / "processed"
            input_path.parent.mkdir()
            input_path.write_text(
                "Route ID,Route Short Name,Route Long Name,Route Type,"
                "Route Color,Route Text Color,Route Sort Order,Custom Field\n"
                "R1,11,Main & First,3,FF0000,FFFFFF,1,custom value\n",
                encoding="utf-8",
            )

            output_path, status = route_cleaner.clean_routes(input_path, output_dir)

            self.assertEqual(output_path, output_dir / "Routes.csv")
            self.assertEqual(
                output_path.read_text(encoding="utf-8"),
                "Route ID,Route Long Name,Route Type,Custom Field\n"
                "R1,Main & First,3,custom value\n",
            )
            self.assertEqual(status, "cleaned")

    def test_cleaning_rejects_a_file_without_a_header(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "Routes.csv"
            input_path.write_text("", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "No header row"):
                route_cleaner.clean_routes(input_path, root / "processed")


if __name__ == "__main__":
    import unittest

    unittest.main()