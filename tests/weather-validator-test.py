"""Tests for the academic-year weather validator."""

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
    / "weather-validator.py"
)
_loader = importlib.machinery.SourceFileLoader(
    "weather_validator", str(_validator_file)
)
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
weather_validator = importlib.util.module_from_spec(_spec)
_loader.exec_module(weather_validator)

VALID_HEADERS = (
    "Station Longitude",
    "Station Latitude",
    "Station Name",
    "Station Climate ID",
    "Date",
    "Time (LST)",
    "Temperature (Celsius)",
    "Precipitation (mm)",
    "Wind Chill",
    "Snow On Ground (cm)",
)


class TestWeatherValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.weather_dir = Path(self.temp_dir.name) / "weather"
        self.weather_dir.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_month(self, year, month, contents=None):
        filename = (
            f"Hourly-Weather-{weather_validator.MONTH_ABBR[month]}-"
            f"{year}-With-Snow.csv"
        )
        if contents is None:
            contents = ",".join(VALID_HEADERS) + "\n"
            contents += ",".join("value" for _ in VALID_HEADERS) + "\n"
        (self.weather_dir / filename).write_text(contents, encoding="utf-8")

    def write_academic_year(self):
        for year, month in weather_validator.get_academic_year_months(2023):
            self.write_month(year, month)

    def test_default_weather_directory_is_under_project_root(self):
        self.assertEqual(
            weather_validator.WEATHER_DIR,
            weather_validator.WEATHER_DIRS["processed"],
        )

    def test_academic_year_months_cross_calendar_years(self):
        self.assertEqual(
            weather_validator.get_academic_year_months(2023),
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
            weather_validator.validate_weather_data(2023, self.weather_dir), []
        )

    def test_missing_month_is_reported(self):
        self.write_academic_year()
        (self.weather_dir / "Hourly-Weather-Oct-2023-With-Snow.csv").unlink()

        errors = weather_validator.validate_weather_data(2023, self.weather_dir)

        self.assertTrue(
            any("Hourly-Weather-Oct-2023-With-Snow.csv" in error for error in errors)
        )

    def test_header_only_file_is_rejected(self):
        self.write_academic_year()
        self.write_month(2023, 9, ",".join(VALID_HEADERS) + "\n")

        errors = weather_validator.validate_weather_data(2023, self.weather_dir)

        self.assertTrue(
            any("Hourly-Weather-Sep-2023-With-Snow.csv" in error for error in errors)
        )

    def test_invalid_schema_is_reported(self):
        self.write_academic_year()
        invalid_headers = list(VALID_HEADERS)
        invalid_headers[0], invalid_headers[1] = invalid_headers[1], invalid_headers[0]
        self.write_month(
            2023,
            9,
            ",".join(invalid_headers) + "\n"
            + ",".join("value" for _ in invalid_headers)
            + "\n",
        )

        errors = weather_validator.validate_weather_data(2023, self.weather_dir)

        self.assertTrue(
            any(
                "Hourly-Weather-Sep-2023-With-Snow.csv" in error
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

        errors = weather_validator.validate_weather_data(2023, self.weather_dir)

        self.assertTrue(
            any("Hourly-Weather-Sep-2023-With-Snow.csv" in error for error in errors)
        )

    def test_missing_weather_directory_is_reported(self):
        missing_dir = self.weather_dir / "missing"

        errors = weather_validator.validate_weather_data(2023, missing_dir)

        self.assertTrue(any(str(missing_dir) in error for error in errors))


if __name__ == "__main__":
    import unittest

    unittest.main()