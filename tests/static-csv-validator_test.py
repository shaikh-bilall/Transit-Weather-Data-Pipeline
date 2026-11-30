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
    "Routes.csv": ("Route ID", "Route Type"),
    "Neighborhoods.csv": ("Name", "Location"),
}


class TestStaticCsvValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root_dir = Path(self.temp_dir.name)
        self.routes_dir = self.root_dir / "routes"
        self.neighborhood_dir = self.root_dir / "neighborhood"
        self.routes_dir.mkdir()
        self.neighborhood_dir.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_required_files(self):
        columns = VALID_HEADERS["Neighborhoods.csv"]
        contents = ",".join(columns) + "\n" + ",".join(
            "value" for _ in columns
        ) + "\n"
        (self.neighborhood_dir / "Neighborhoods.csv").write_text(
            contents, encoding="utf-8"
        )
        columns = VALID_HEADERS["Routes.csv"]
        contents = ",".join(columns) + "\n" + ",".join(
            "value" for _ in columns
        ) + "\n"
        (self.routes_dir / "Routes.csv").write_text(contents, encoding="utf-8")

    def validate(self):
        return static_csv_validator.validate_static_csv_data(
            self.neighborhood_dir,
            self.routes_dir,
        )

    def test_default_directories_are_processed_static_csv_directories(self):
        self.assertEqual(
            static_csv_validator.ROUTES_DIR,
            static_csv_validator.ROUTES_DIRS["processed"],
        )
        self.assertEqual(
            static_csv_validator.NEIGHBORHOOD_DIR,
            static_csv_validator.NEIGHBORHOOD_DIRS["processed"],
        )

    def test_all_required_files_are_valid(self):
        self.write_required_files()

        self.assertEqual(self.validate(), [])

    def test_missing_required_files_are_reported(self):
        for directory, filename in (
            (self.routes_dir, "Routes.csv"),
            (self.neighborhood_dir, "Neighborhoods.csv"),
        ):
            with self.subTest(filename=filename):
                self.write_required_files()
                (directory / filename).unlink()

                errors = self.validate()

                self.assertEqual(len(errors), 1)
                self.assertIn(filename, errors[0])

    def test_empty_required_files_are_reported(self):
        for directory, filename in (
            (self.routes_dir, "Routes.csv"),
            (self.neighborhood_dir, "Neighborhoods.csv"),
        ):
            with self.subTest(filename=filename):
                self.write_required_files()
                (directory / filename).write_text("", encoding="utf-8")

                errors = self.validate()

                self.assertTrue(any(filename in error for error in errors))

    def test_invalid_schemas_are_reported(self):
        for directory, filename, contents in (
            (self.routes_dir, "Routes.csv", "Route ID\nR1\n"),
            (
                self.neighborhood_dir,
                "Neighborhoods.csv",
                "Name,Area\nCentral,value\n",
            ),
        ):
            with self.subTest(filename=filename):
                self.write_required_files()
                (directory / filename).write_text(contents, encoding="utf-8")

                errors = self.validate()

                self.assertTrue(
                    any(filename in error and "schema" in error.lower()
                        for error in errors)
                )

    def test_header_only_required_files_are_reported(self):
        for directory, filename in (
            (self.routes_dir, "Routes.csv"),
            (self.neighborhood_dir, "Neighborhoods.csv"),
        ):
            with self.subTest(filename=filename):
                self.write_required_files()
                (directory / filename).write_text(
                    ",".join(VALID_HEADERS[filename]) + "\n", encoding="utf-8"
                )

                errors = self.validate()

                self.assertTrue(any(filename in error for error in errors))

    def test_stops_are_not_static_files(self):
        self.write_required_files()
        self.assertNotIn("Stops.csv", static_csv_validator.CSV_SCHEMAS)
        self.assertEqual(self.validate(), [])

    def test_missing_processed_directory_is_reported(self):
        self.neighborhood_dir.rmdir()

        errors = self.validate()

        self.assertTrue(any(str(self.neighborhood_dir) in error for error in errors))


if __name__ == "__main__":
    import unittest

    unittest.main()