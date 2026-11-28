"""Tests for the academic-year transit validator."""

import importlib.machinery
import importlib.util
import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

_project_root = Path(__file__).resolve().parent.parent
_validator_file = (
    _project_root
    / "src"
    / "transit-weather-data-pipeline"
    / "validator"
    / "transit-validator.py"
)
_loader = importlib.machinery.SourceFileLoader(
    "transit_validator", str(_validator_file)
)
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
transit_validator = importlib.util.module_from_spec(_spec)
_loader.exec_module(transit_validator)

VALID_HEADERS = (
    "Scheduled Date",
    "Scheduled Time",
    "Longitude",
    "Latitude",
)


class TestTransitValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.transit_dir = Path(self.temp_dir.name) / "transit"
        self.transit_dir.mkdir()

    def test_default_transit_directory_is_under_project_root(self):
        self.assertEqual(
            transit_validator.TRANSIT_DIR,
            transit_validator.TRANSIT_DIRS["processed"],
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_month(self, year, month, contents=None):
        filename = f"Transit-{transit_validator.MONTH_NAMES[month]}-{year}.csv"
        if contents is None:
            contents = ",".join(VALID_HEADERS) + "\n"
            contents += ",".join("value" for _ in VALID_HEADERS) + "\n"
        (self.transit_dir / filename).write_text(contents, encoding="utf-8")

    def write_academic_year(self):
        for year, month in transit_validator.get_academic_year_months(2023):
            self.write_month(year, month)

    def test_academic_year_months_cross_calendar_years(self):
        self.assertEqual(
            transit_validator.get_academic_year_months(2023),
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
            transit_validator.validate_transit_data(2023, self.transit_dir), []
        )

    def test_missing_month_is_reported(self):
        self.write_academic_year()
        (self.transit_dir / "Transit-October-2023.csv").unlink()

        errors = transit_validator.validate_transit_data(2023, self.transit_dir)

        self.assertTrue(any("Transit-October-2023.csv" in error for error in errors))

    def test_header_only_file_is_rejected(self):
        self.write_academic_year()
        self.write_month(2023, 9, ",".join(VALID_HEADERS) + "\n")

        errors = transit_validator.validate_transit_data(2023, self.transit_dir)

        self.assertTrue(any("Transit-September-2023.csv" in error for error in errors))

    def test_invalid_schema_is_reported(self):
        self.write_academic_year()
        self.write_month(2023, 9, "Scheduled Date,Longitude\n2023-09-01,-97.1\n")

        errors = transit_validator.validate_transit_data(2023, self.transit_dir)

        self.assertTrue(
            any(
                "Transit-September-2023.csv" in error and "schema" in error.lower()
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

        errors = transit_validator.validate_transit_data(2023, self.transit_dir)

        self.assertTrue(any("Transit-September-2023.csv" in error for error in errors))

    def test_missing_transit_directory_is_reported(self):
        missing_dir = self.transit_dir / "missing"

        errors = transit_validator.validate_transit_data(2023, missing_dir)

        self.assertTrue(any(str(missing_dir) in error for error in errors))

    def test_main_reports_validation_success_on_one_line(self):
        output = io.StringIO()
        with (
            mock.patch.object(
                transit_validator, "validate_transit_data", return_value=[]
            ),
            redirect_stdout(output),
        ):
            result = transit_validator.main(["2023"])

        self.assertEqual(result, 0)
        self.assertEqual(
            output.getvalue(),
            "Transit Validator Success: academic year 2023-2024 "
            "passed validation successfully.\n",
        )

    def test_main_reports_validation_failure_on_one_line(self):
        output = io.StringIO()
        with (
            mock.patch.object(
                transit_validator,
                "validate_transit_data",
                return_value=["Missing required file: Transit-September-2023.csv"],
            ),
            redirect_stdout(output),
        ):
            result = transit_validator.main(["2023"])

        self.assertEqual(result, 1)
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        self.assertTrue(output.getvalue().startswith("Transit Validator Failure: "))


if __name__ == "__main__":
    import unittest

    unittest.main()