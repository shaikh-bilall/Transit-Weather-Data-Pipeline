"""Tests for the file-based cleaner command-line interfaces."""

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import load_script

transit_cleaner = load_script("cleaner/transit-cleaner.py")
daily_weather_cleaner = load_script("cleaner/daily-weather-cleaner.py")
hourly_weather_cleaner = load_script("cleaner/hourly-weather-cleaner.py")

CLEANER_FILENAMES = (
    (transit_cleaner, "on_time_performance_2023_07.csv"),
    (daily_weather_cleaner, "en_climate_daily_MB_502S001_2023_P1D.csv"),
    (hourly_weather_cleaner, "en_climate_hourly_MB_502S001_07-2023_P1H.csv"),
)


class TestCleanerCli(TestCase):
    def test_transit_cleaner_drops_rows_with_empty_route_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_dir = root / "staging"
            output_dir = root / "processed"
            input_dir.mkdir()
            input_file = input_dir / "on_time_performance_2023_07.csv"
            input_file.write_text(
                "Route Number,Route Destination,Scheduled Time,Location\n"
                '15,Downtown,2023-07-01 08:00,"POINT (-97.1 49.8)"\n'
                ',Downtown,2023-07-01 08:01,"POINT (-97.1 49.8)"\n'
                '16,,2023-07-01 08:02,"POINT (-97.1 49.8)"\n'
                '  ,Downtown,2023-07-01 08:03,"POINT (-97.1 49.8)"\n'
                '17,   ,2023-07-01 08:04,"POINT (-97.1 49.8)"\n',
                encoding="utf-8",
            )

            with (
                mock.patch.object(transit_cleaner, "INPUT_DIR", input_dir),
                mock.patch.object(transit_cleaner, "OUTPUT_DIR", output_dir),
                redirect_stdout(io.StringIO()),
            ):
                transit_cleaner.main(
                    ["--input-filename", input_file.name]
                )

            self.assertEqual(
                (output_dir / "Transit-July-2023.csv").read_text(
                    encoding="utf-8"
                ),
                "Route Number,Route Destination,Scheduled Date,"
                "Scheduled Time,Longitude,Latitude\n"
                "15,Downtown,2023-07-01,08:00,-97.1,49.8\n",
            )

    def test_transit_cleaner_drops_school_charter_routes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_dir = root / "staging"
            output_dir = root / "processed"
            input_dir.mkdir()
            input_file = input_dir / "on_time_performance_2023_09.csv"
            input_file.write_text(
                "Route Number,Route Destination,Scheduled Time,Location\n"
                '15,Downtown,2023-09-01 08:00,"POINT (-97.1 49.8)"\n'
                'S401,School Charter,2023-09-01 08:01,"POINT (-97.1 49.8)"\n'
                's443,Island Lakes,2023-09-01 08:02,"POINT (-97.1 49.8)"\n'
                'SPECIAL,Downtown,2023-09-01 08:03,"POINT (-97.1 49.8)"\n',
                encoding="utf-8",
            )

            with (
                mock.patch.object(transit_cleaner, "INPUT_DIR", input_dir),
                mock.patch.object(transit_cleaner, "OUTPUT_DIR", output_dir),
                redirect_stdout(io.StringIO()),
            ):
                transit_cleaner.main(["--input-filename", input_file.name])

            self.assertEqual(
                (output_dir / "Transit-September-2023.csv").read_text(encoding="utf-8"),
                "Route Number,Route Destination,Scheduled Date,"
                "Scheduled Time,Longitude,Latitude\n"
                "15,Downtown,2023-09-01,08:00,-97.1,49.8\n"
                "SPECIAL,Downtown,2023-09-01,08:03,-97.1,49.8\n",
            )

    def test_school_route_pattern(self):
        for route in ("S401", "s443", " S1 "):
            self.assertTrue(transit_cleaner.is_school_route(route))
        for route in ("BLUE", "15", "SP1", "S", "211"):
            self.assertFalse(transit_cleaner.is_school_route(route))

    def test_cleaner_directories_use_shared_directory_maps(self):
        cases = (
            (transit_cleaner, transit_cleaner.TRANSIT_DIRS["staging"], transit_cleaner.TRANSIT_DIRS["processed"]),
            (
                daily_weather_cleaner,
                daily_weather_cleaner.WEATHER_DAILY_DIRS["raw"],
                daily_weather_cleaner.WEATHER_DAILY_DIRS["staging"],
            ),
            (
                hourly_weather_cleaner,
                hourly_weather_cleaner.WEATHER_HOURLY_DIRS["raw"],
                hourly_weather_cleaner.WEATHER_HOURLY_DIRS["staging"],
            ),
        )
        for cleaner, expected_input, expected_output in cases:
            with self.subTest(cleaner=cleaner.__name__):
                self.assertEqual(cleaner.INPUT_DIR, expected_input)
                self.assertEqual(cleaner.OUTPUT_DIR, expected_output)

    def test_named_input_filenames_are_accepted(self):
        for cleaner, filename in CLEANER_FILENAMES:
            with self.subTest(cleaner=cleaner.__name__):
                config = cleaner.parse_args(["--input-filename", filename])
                self.assertEqual(config.input_filename, filename)

    def test_missing_filenames_are_rejected(self):
        for cleaner, _filename in CLEANER_FILENAMES:
            with self.subTest(cleaner=cleaner.__name__), self.assertRaises(SystemExit):
                cleaner.parse_args([])

    def test_positional_filenames_are_rejected(self):
        for cleaner, filename in CLEANER_FILENAMES:
            with self.subTest(cleaner=cleaner.__name__), self.assertRaises(SystemExit):
                cleaner.parse_args([filename])


if __name__ == "__main__":
    import unittest

    unittest.main()