"""Tests for the cleaner command-line interfaces."""

import importlib.util
from pathlib import Path
from unittest import TestCase

_cleaner_dir = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "cleaner"
)


def _load_cleaner(module_name, filename):
    spec = importlib.util.spec_from_file_location(
        module_name, _cleaner_dir / filename
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


transit_cleaner = _load_cleaner("transit_cleaner", "transit-cleaner.py")
daily_weather_cleaner = _load_cleaner(
    "daily_weather_cleaner", "daily-weather-cleaner.py"
)
hourly_weather_cleaner = _load_cleaner(
    "hourly_weather_cleaner", "hourly-weather-cleaner.py"
)
weather_merger = _load_cleaner(
    "hourly_daily_weather_merger", "hourly-daily-weather-merger.py"
)


class TestCleanerCli(TestCase):
    def test_named_input_filenames_are_accepted(self):
        cases = [
            (transit_cleaner, "--input-filename", "on_time_performance_2023_07.csv"),
            (
                daily_weather_cleaner,
                "--input-filename",
                "en_climate_daily_MB_502S001_2023_P1D.csv",
            ),
            (
                hourly_weather_cleaner,
                "--input-filename",
                "en_climate_hourly_MB_502S001_07-2023_P1H.csv",
            ),
            (
                weather_merger,
                "--daily-filename",
                "Daily-Weather-Fall-2023.csv",
            ),
        ]

        for cleaner, option, filename in cases:
            with self.subTest(cleaner=cleaner.__name__):
                config = cleaner.parse_args([option, filename])
                argument = option[2:].replace("-", "_")
                self.assertEqual(getattr(config, argument), filename)

    def test_missing_filenames_are_rejected(self):
        for cleaner in (
            transit_cleaner,
            daily_weather_cleaner,
            hourly_weather_cleaner,
            weather_merger,
        ):
            with self.subTest(cleaner=cleaner.__name__):
                with self.assertRaises(SystemExit):
                    cleaner.parse_args([])

    def test_positional_filenames_are_rejected(self):
        filenames = (
            "on_time_performance_2023_07.csv",
            "en_climate_daily_MB_502S001_2023_P1D.csv",
            "en_climate_hourly_MB_502S001_07-2023_P1H.csv",
            "Daily-Weather-Fall-2023.csv",
        )

        for cleaner, filename in zip(
            (
                transit_cleaner,
                daily_weather_cleaner,
                hourly_weather_cleaner,
                weather_merger,
            ),
            filenames,
        ):
            with self.subTest(cleaner=cleaner.__name__):
                with self.assertRaises(SystemExit):
                    cleaner.parse_args([filename])


if __name__ == "__main__":
    import unittest

    unittest.main()