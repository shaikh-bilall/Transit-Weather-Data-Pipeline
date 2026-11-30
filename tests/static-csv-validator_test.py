"""Tests for the processed static CSV validator."""

import importlib.machinery
import importlib.util
import tempfile
from pathlib import Path
from unittest import TestCase

_project_root = Path(__file__).resolve().parent.parent
_validator_file = (
    _project_root
    / "src"
    / "transit-weather-data-pipeline"
    / "validator"
    / "static-csv-validator.py"
)
_loader = importlib.machinery.SourceFileLoader(
    "static_csv_validator", str(_validator_file)
)
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
static_csv_validator = importlib.util.module_from_spec(_spec)
_loader.exec_module(static_csv_validator)

VALID_HEADERS = {
    "Neighborhoods.csv": ("Name", "Location"),
}


class TestStaticCsvValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root_dir = Path(self.temp_dir.name)
        self.neighborhood_dir = self.root_dir / "neighborhood"
        self.neighborhood_dir.mkdir()
        self.path = self.neighborhood_dir / "Neighborhoods.csv"

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_required_files(self):
        columns = VALID_HEADERS["Neighborhoods.csv"]
        contents = ",".join(columns) + "\n" + ",".join("value" for _ in columns) + "\n"
        self.path.write_text(contents, encoding="utf-8")

    def validate(self):
        return static_csv_validator.validate_static_csv_data(self.neighborhood_dir)

    def test_default_directory_is_the_processed_neighborhood_directory(self):
        self.assertEqual(
            static_csv_validator.NEIGHBORHOOD_DIR,
            static_csv_validator.NEIGHBORHOOD_DIRS["processed"],
        )

    def test_all_required_files_are_valid(self):
        self.write_required_files()
        self.assertEqual(self.validate(), [])

    def test_missing_required_file_is_reported(self):
        errors = self.validate()
        self.assertEqual(len(errors), 1)
        self.assertIn("Neighborhoods.csv", errors[0])

    def test_empty_required_file_is_reported(self):
        self.path.write_text("", encoding="utf-8")
        self.assertTrue(any("Neighborhoods.csv" in error for error in self.validate()))

    def test_invalid_schema_is_reported(self):
        self.path.write_text("Name,Area\nCentral,value\n", encoding="utf-8")
        self.assertTrue(
            any("Neighborhoods.csv" in error and "schema" in error.lower() for error in self.validate())
        )

    def test_header_only_required_file_is_reported(self):
        self.path.write_text("Name,Location\n", encoding="utf-8")
        self.assertTrue(any("Neighborhoods.csv" in error for error in self.validate()))

    def test_stops_and_routes_are_not_static_files(self):
        self.write_required_files()
        self.assertEqual(static_csv_validator.NEIGHBORHOOD_COLUMNS, ("Name", "Location"))
        self.assertEqual(self.validate(), [])

    def test_missing_processed_directory_is_reported(self):
        self.neighborhood_dir.rmdir()
        errors = self.validate()
        self.assertTrue(any(str(self.neighborhood_dir) in error for error in errors))


if __name__ == "__main__":
    import unittest

    unittest.main()
