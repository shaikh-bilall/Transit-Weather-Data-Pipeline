"""Tests for the academic-year Pass-up validator."""

import calendar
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
    / "passup-validator.py"
)
_loader = importlib.machinery.SourceFileLoader(
    "passup_validator", str(_validator_file)
)
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
passup_validator = importlib.util.module_from_spec(_spec)
_loader.exec_module(passup_validator)

VALID_HEADERS = (
    "Pass-Up ID",
    "Date",
    "Time",
    "Route Number",
    "Route Destination",
    "Longitude",
    "Latitude",
    "Neighborhood Name",
)


class TestPassupValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.passup_dir = Path(self.temp_dir.name) / "passup"
        self.passup_dir.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_default_passup_directory_is_under_project_root(self):
        self.assertEqual(
            passup_validator.PASSUP_DIR,
            passup_validator.PASSUP_DIRS["processed"],
        )

    def write_month(self, year, month, contents=None):
        filename = (
            f"PassUp-{calendar.month_abbr[month]}-{year}-"
            "by-Neighborhood.csv"
        )
        if contents is None:
            contents = ",".join(VALID_HEADERS) + "\n"
            contents += ",".join("value" for _ in VALID_HEADERS) + "\n"
        (self.passup_dir / filename).write_text(contents, encoding="utf-8")

    def write_academic_year(self):
        for year, month in passup_validator.academic_year_months(2023):
            self.write_month(year, month)

    def test_academic_year_months_cross_calendar_years(self):
        self.assertEqual(
            passup_validator.academic_year_months(2023),
            [
                (2023, 9),
                (2023, 10),
                (2023, 11),
                (2023, 12),
                (2024, 1),
                (2024, 2),
                (2024, 3),
                (2024, 4),
            ],
        )

    def test_all_months_with_data_are_valid(self):
        self.write_academic_year()

        self.assertEqual(
            passup_validator.validate_passup_data(2023, self.passup_dir), []
        )

    def test_missing_month_is_reported(self):
        self.write_academic_year()
        (self.passup_dir / "PassUp-Oct-2023-by-Neighborhood.csv").unlink()

        errors = passup_validator.validate_passup_data(2023, self.passup_dir)

        self.assertTrue(
            any("PassUp-Oct-2023-by-Neighborhood.csv" in error for error in errors)
        )

    def test_header_only_file_is_rejected(self):
        self.write_academic_year()
        self.write_month(2023, 9, ",".join(VALID_HEADERS) + "\n")

        errors = passup_validator.validate_passup_data(2023, self.passup_dir)

        self.assertTrue(
            any("PassUp-Sep-2023-by-Neighborhood.csv" in error for error in errors)
        )

    def test_invalid_schema_is_reported(self):
        self.write_academic_year()
        self.write_month(2023, 9, "Pass-Up ID,Time,Route Number\none,now,15\n")

        errors = passup_validator.validate_passup_data(2023, self.passup_dir)

        self.assertTrue(
            any(
                "PassUp-Sep-2023-by-Neighborhood.csv" in error
                and "schema" in error.lower()
                for error in errors
            )
        )

    def test_old_neighborhood_header_is_rejected(self):
        self.write_academic_year()
        old_headers = VALID_HEADERS[:-1] + ("neighborhood",)
        self.write_month(
            2023,
            9,
            ",".join(old_headers) + "\n" + ",".join("value" for _ in old_headers) + "\n",
        )

        errors = passup_validator.validate_passup_data(2023, self.passup_dir)

        self.assertTrue(
            any(
                "PassUp-Sep-2023-by-Neighborhood.csv" in error
                and "schema" in error.lower()
                for error in errors
            )
        )

    def test_combined_timestamp_header_is_rejected(self):
        self.write_academic_year()
        old_headers = tuple(column for column in VALID_HEADERS if column != "Date")
        self.write_month(
            2023,
            9,
            ",".join(old_headers) + "\n" + ",".join("value" for _ in old_headers) + "\n",
        )

        errors = passup_validator.validate_passup_data(2023, self.passup_dir)

        self.assertTrue(
            any(
                "PassUp-Sep-2023-by-Neighborhood.csv" in error
                and "schema" in error.lower()
                for error in errors
            )
        )

    def test_blank_rows_do_not_count_as_data(self):
        self.write_academic_year()
        self.write_month(
            2023,
            9,
            ",".join(VALID_HEADERS) + "\n" + ",".join(" " for _ in VALID_HEADERS) + "\n",
        )

        errors = passup_validator.validate_passup_data(2023, self.passup_dir)

        self.assertTrue(
            any("PassUp-Sep-2023-by-Neighborhood.csv" in error for error in errors)
        )

    def test_missing_passup_directory_is_reported(self):
        missing_dir = self.passup_dir / "missing"

        errors = passup_validator.validate_passup_data(2023, missing_dir)

        self.assertTrue(any(str(missing_dir) in error for error in errors))


if __name__ == "__main__":
    import unittest

    unittest.main()