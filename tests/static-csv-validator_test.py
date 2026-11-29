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
    "Stops.csv": ("Stop Number", "Stop Name", "Latitude", "Longitude"),
    "Routes.csv": ("Route ID", "Route Short Name", "Route Type"),
    "Neighborhoods.csv": ("Name", "Location"),
    "Stops-With-Neighborhoods.csv": (
        "Stop Number",
        "Stop Name",
        "Neighborhood Name",
        "Longitude",
        "Latitude",
    ),
}


class TestStaticCsvValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root_dir = Path(self.temp_dir.name)
        self.stops_dir = self.root_dir / "stops"
        self.staging_stops_dir = self.root_dir / "staging-stops"
        self.routes_dir = self.root_dir / "routes"
        self.neighborhood_dir = self.root_dir / "neighborhood"
        self.stops_dir.mkdir()
        self.staging_stops_dir.mkdir()
        self.routes_dir.mkdir()
        self.neighborhood_dir.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_required_files(self):
        for filename in ("Stops.csv", "Stops-With-Neighborhoods.csv"):
            columns = VALID_HEADERS[filename]
            contents = ",".join(columns) + "\n" + ",".join(
                "value" for _ in columns
            ) + "\n"
            directory = (
                self.staging_stops_dir if filename == "Stops.csv" else self.stops_dir
            )
            (directory / filename).write_text(contents, encoding="utf-8")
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
            self.stops_dir,
            self.neighborhood_dir,
            self.routes_dir,
            self.staging_stops_dir,
        )

    def test_default_directories_are_processed_static_csv_directories(self):
        self.assertEqual(
            static_csv_validator.STOPS_DIR,
            static_csv_validator.STOPS_DIRS["processed"],
        )
        self.assertEqual(
            static_csv_validator.STAGING_STOPS_DIR,
            static_csv_validator.STOPS_DIRS["staging"],
        )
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
            (self.staging_stops_dir, "Stops.csv"),
            (self.routes_dir, "Routes.csv"),
            (self.neighborhood_dir, "Neighborhoods.csv"),
            (self.stops_dir, "Stops-With-Neighborhoods.csv"),
        ):
            with self.subTest(filename=filename):
                self.write_required_files()
                (directory / filename).unlink()

                errors = self.validate()

                self.assertEqual(len(errors), 1)
                self.assertIn(filename, errors[0])

    def test_empty_required_files_are_reported(self):
        for directory, filename in (
            (self.staging_stops_dir, "Stops.csv"),
            (self.routes_dir, "Routes.csv"),
            (self.neighborhood_dir, "Neighborhoods.csv"),
            (self.stops_dir, "Stops-With-Neighborhoods.csv"),
        ):
            with self.subTest(filename=filename):
                self.write_required_files()
                (directory / filename).write_text("", encoding="utf-8")

                errors = self.validate()

                self.assertTrue(any(filename in error for error in errors))

    def test_invalid_schemas_are_reported(self):
        for directory, filename, contents in (
            (self.staging_stops_dir, "Stops.csv", "Stop Name,Latitude\nvalue,value\n"),
            (self.routes_dir, "Routes.csv", "Route ID,Route Type\nR1,3\n"),
            (
                self.neighborhood_dir,
                "Neighborhoods.csv",
                "Name,Area\nCentral,value\n",
            ),
            (
                self.stops_dir,
                "Stops-With-Neighborhoods.csv",
                "Stop Number,neighborhood,flagged,all_neighborhoods\n"
                "100,Central,false,\n",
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
            (self.staging_stops_dir, "Stops.csv"),
            (self.routes_dir, "Routes.csv"),
            (self.neighborhood_dir, "Neighborhoods.csv"),
            (self.stops_dir, "Stops-With-Neighborhoods.csv"),
        ):
            with self.subTest(filename=filename):
                self.write_required_files()
                (directory / filename).write_text(
                    ",".join(VALID_HEADERS[filename]) + "\n", encoding="utf-8"
                )

                errors = self.validate()

                self.assertTrue(any(filename in error for error in errors))

    def test_missing_processed_directory_is_reported(self):
        self.neighborhood_dir.rmdir()

        errors = self.validate()

        self.assertTrue(any(str(self.neighborhood_dir) in error for error in errors))


if __name__ == "__main__":
    import unittest

    unittest.main()