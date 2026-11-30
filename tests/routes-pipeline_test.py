"""Tests for the academic-year routes exporter and validator."""

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from db_support import load_script, write_csv

pipeline = load_script("exporter/routes-pipeline.py")
validator = load_script("validator/routes-validator.py")

COLUMNS = ["Route Number", "Route Destination", "Route Long Name", "Source Archive"]


class TestRoutesPipeline(TestCase):
    def run_main(self, statuses=(0, 0), files_exist=True):
        calls = []
        statuses = list(statuses)

        def fake_run(script, arguments, label):
            calls.append((script.name, tuple(arguments)))
            return statuses.pop(0)

        output = io.StringIO()
        with (
            mock.patch.object(pipeline, "run_script", side_effect=fake_run),
            mock.patch.object(pipeline, "require_file", return_value=files_exist),
            redirect_stdout(output),
        ):
            result = pipeline.main(["2023"])
        return result, calls, output.getvalue()

    def test_downloads_then_cleans_the_years_routes(self):
        result, calls, output = self.run_main()
        self.assertEqual(result, 0)
        self.assertEqual(calls, [
            ("route-download.py", ("--year", "2023")),
            ("route-cleaner.py", ("--year", "2023")),
        ])
        self.assertIn("Routes Pipeline Success: academic year 2023-2024", output)

    def test_failed_download_skips_the_clean(self):
        result, calls, output = self.run_main(statuses=(1,))
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("Routes download (2023)", output)

    def test_missing_output_is_a_failure(self):
        result, calls, output = self.run_main(files_exist=False)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("Routes-2023.csv", output)


class TestRoutesValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.processed = Path(self.temp_dir.name)
        self.path = self.processed / "Routes-2023.csv"

    def tearDown(self):
        self.temp_dir.cleanup()

    def validate(self, year=2023):
        return validator.validate_routes_data(year, self.processed)

    def test_valid_year(self):
        write_csv(self.path, COLUMNS, [["24", "Unicity", "Ness", "2023-09-03"], ["24", "City Hall", "Ness", "2023-09-03"]])
        self.assertEqual(self.validate(), [])

    def test_other_year_is_missing(self):
        write_csv(self.path, COLUMNS, [["24", "Unicity", "Ness", "2023-09-03"]])
        self.assertTrue(any("Routes-2022.csv" in e for e in self.validate(2022)))

    def test_destination_column_is_required(self):
        write_csv(self.path, ["Route Number"], [["24"]])
        self.assertTrue(any("Route Destination" in e for e in self.validate()))

    def test_empty_and_duplicate_pairs_are_reported(self):
        write_csv(self.path, COLUMNS, [
            ["24", "Unicity", "Ness", "a"],
            ["24", "Unicity", "Ness", "b"],
            ["24", "", "Ness", "a"],
        ])
        errors = self.validate()
        self.assertTrue(any("1 row(s)" in e and "empty" in e for e in errors))
        self.assertTrue(any("1 duplicate" in e for e in errors))

    def test_header_only_file_is_reported(self):
        write_csv(self.path, COLUMNS, [])
        self.assertTrue(any("No data rows" in e for e in self.validate()))

    def test_main_is_one_line(self):
        output = io.StringIO()
        with (
            mock.patch.object(validator, "validate_routes_data", return_value=["x: bad"]),
            redirect_stdout(output),
        ):
            self.assertEqual(validator.main(["2023"]), 1)
        self.assertEqual(
            output.getvalue().strip(),
            "Routes Validator Failure: academic year 2023-2024: x: bad",
        )


if __name__ == "__main__":
    import unittest

    unittest.main()
