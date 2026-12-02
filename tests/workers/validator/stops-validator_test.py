"""Tests for the academic-year stops validator."""

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import load_script, write_csv

validator = load_script("validator/stops-validator.py")

MERGED = ["Stop Number", "Stop Name", "Neighborhood Name", "Longitude", "Latitude"]


class TestStopsValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.processed = Path(self.temp_dir.name) / "processed"
        write_csv(self.processed / "Stops-With-Neighborhoods-2023.csv", MERGED, [["1", "A", "N", "-97.1", "49.9"]])

    def tearDown(self):
        self.temp_dir.cleanup()

    def validate(self, year=2023):
        return validator.validate_stops_data(year, self.processed)

    def test_valid_year(self):
        self.assertEqual(self.validate(), [])

    def test_staging_is_not_needed(self):
        # The unused-data deleter removes staging; only processed is validated.
        self.assertFalse((Path(self.temp_dir.name) / "staging").exists())
        self.assertEqual(self.validate(), [])

    def test_other_year_is_missing(self):
        errors = self.validate(2022)
        self.assertEqual(len(errors), 1)
        self.assertIn("Stops-With-Neighborhoods-2022.csv", errors[0])

    def test_merged_header_must_be_exact(self):
        write_csv(self.processed / "Stops-With-Neighborhoods-2023.csv", MERGED + ["Extra"], [["1", "A", "N", "0", "0", "x"]])
        self.assertTrue(any("schema" in e.lower() for e in self.validate()))

    def test_header_only_file_is_reported(self):
        write_csv(self.processed / "Stops-With-Neighborhoods-2023.csv", MERGED, [])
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
            "Stops Validator Failure: academic year 2023-2024 failed validation: x: bad.",
        )


if __name__ == "__main__":
    import unittest

    unittest.main()
