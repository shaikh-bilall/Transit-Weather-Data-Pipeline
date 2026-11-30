"""Tests for the academic-year stops exporter and validator."""

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from db_support import load_script, write_csv

pipeline = load_script("exporter/stops-pipeline.py")
validator = load_script("validator/stops-validator.py")

STAGED = ["Stop Number", "Stop Name", "Latitude", "Longitude"]
MERGED = ["Stop Number", "Stop Name", "Neighborhood Name", "Longitude", "Latitude"]


class TestStopsPipeline(TestCase):
    def run_main(self, statuses=(0, 0, 0), files_exist=True):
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

    def test_downloads_cleans_then_merges_the_years_stops(self):
        result, calls, output = self.run_main()
        self.assertEqual(result, 0)
        self.assertEqual(calls, [
            ("stops-download.py", ("--year", "2023")),
            ("stops-cleaner.py", ("--year", "2023")),
            ("stop-neighborhood-merger.py", ("--year", "2023")),
        ])
        self.assertIn("Stops Pipeline Success: academic year 2023-2024", output)

    def test_failed_clean_skips_the_merge(self):
        result, calls, output = self.run_main(statuses=(0, 1))
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("Stops clean (2023)", output)

    def test_failed_download_skips_the_merge(self):
        result, calls, output = self.run_main(statuses=(1,))
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("Stops download (2023)", output)

    def test_missing_output_is_a_failure(self):
        result, calls, output = self.run_main(files_exist=False)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("Stops-2023.csv", output)


class TestStopsValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.staging = Path(self.temp_dir.name) / "staging"
        self.processed = Path(self.temp_dir.name) / "processed"
        write_csv(self.staging / "Stops-2023.csv", STAGED, [["1", "A", "49.9", "-97.1"]])
        write_csv(self.processed / "Stops-With-Neighborhoods-2023.csv", MERGED, [["1", "A", "N", "-97.1", "49.9"]])

    def tearDown(self):
        self.temp_dir.cleanup()

    def validate(self, year=2023):
        return validator.validate_stops_data(year, self.staging, self.processed)

    def test_valid_year(self):
        self.assertEqual(self.validate(), [])

    def test_other_year_is_missing(self):
        errors = self.validate(2022)
        self.assertTrue(any("Stops-2022.csv" in e for e in errors))
        self.assertTrue(any("Stops-With-Neighborhoods-2022.csv" in e for e in errors))

    def test_merged_header_must_be_exact(self):
        write_csv(self.processed / "Stops-With-Neighborhoods-2023.csv", MERGED + ["Extra"], [["1", "A", "N", "0", "0", "x"]])
        self.assertTrue(any("schema" in e.lower() for e in self.validate()))

    def test_header_only_file_is_reported(self):
        write_csv(self.staging / "Stops-2023.csv", STAGED, [])
        self.assertTrue(any("No data rows" in e for e in self.validate()))

    def test_main_is_one_line(self):
        output = io.StringIO()
        with (
            mock.patch.object(validator, "validate_stops_data", return_value=["x: bad"]),
            redirect_stdout(output),
        ):
            self.assertEqual(validator.main(["2023"]), 1)
        self.assertEqual(
            output.getvalue().strip(),
            "Stops Validator Failure: academic year 2023-2024: x: bad",
        )


if __name__ == "__main__":
    import unittest

    unittest.main()
