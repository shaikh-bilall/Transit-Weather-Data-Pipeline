"""Tests for the cleaner command-line interfaces."""

import importlib.util
import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

import pandas as pd

_cleaner_dir = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "cleaner"
)
_merger_dir = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "merger"
)


def _load_cleaner(module_name, filename):
    spec = importlib.util.spec_from_file_location(
        module_name, _cleaner_dir / filename
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_merger(module_name, filename):
    spec = importlib.util.spec_from_file_location(
        module_name, _merger_dir / filename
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
weather_merger = _load_merger(
    "hourly_daily_weather_merger", "hourly-daily-weather-merger.py"
)
passup_neighborhood_merger = _load_merger(
    "passup_neighborhood_merger", "passup-neighborhood-merger.py"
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
            (
                transit_cleaner,
                {"INPUT_DIR": transit_cleaner.TRANSIT_DIRS["staging"]},
                transit_cleaner.TRANSIT_DIRS["processed"],
            ),
            (
                daily_weather_cleaner,
                {"INPUT_DIR": daily_weather_cleaner.WEATHER_DAILY_DIRS["raw"]},
                daily_weather_cleaner.WEATHER_DAILY_DIRS["staging"],
            ),
            (
                hourly_weather_cleaner,
                {"INPUT_DIR": hourly_weather_cleaner.WEATHER_HOURLY_DIRS["raw"]},
                hourly_weather_cleaner.WEATHER_HOURLY_DIRS["staging"],
            ),
            (
                weather_merger,
                {
                    "DAILY_INPUT_DIR": weather_merger.WEATHER_DAILY_DIRS[
                        "staging"
                    ],
                    "HOURLY_INPUT_DIR": weather_merger.WEATHER_HOURLY_DIRS[
                        "staging"
                    ],
                },
                weather_merger.WEATHER_DIRS["processed"],
            ),
            (
                passup_neighborhood_merger,
                {
                    "INPUT_DIR": passup_neighborhood_merger.PASSUP_DIRS[
                        "staging"
                    ]
                },
                passup_neighborhood_merger.PASSUP_DIRS["processed"],
            ),
        )

        for cleaner, expected_inputs, expected_output in cases:
            with self.subTest(cleaner=cleaner.__name__):
                for directory_name, expected_input in expected_inputs.items():
                    self.assertEqual(
                        getattr(cleaner, directory_name), expected_input
                    )
                self.assertEqual(cleaner.OUTPUT_DIR, expected_output)

        self.assertEqual(
            passup_neighborhood_merger.NEIGHBORHOODS_CSV,
            passup_neighborhood_merger.NEIGHBORHOOD_DIRS["processed"]
            / "Neighborhoods.csv",
        )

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
            (
                passup_neighborhood_merger,
                "--input-filename",
                "PassUp-Sep-2023.csv",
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
            passup_neighborhood_merger,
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
            "PassUp-Sep-2023.csv",
        )

        for cleaner, filename in zip(
            (
                transit_cleaner,
                daily_weather_cleaner,
                hourly_weather_cleaner,
                weather_merger,
                passup_neighborhood_merger,
            ),
            filenames,
        ):
            with self.subTest(cleaner=cleaner.__name__):
                with self.assertRaises(SystemExit):
                    cleaner.parse_args([filename])

    def test_neighborhood_merger_processes_the_requested_input(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            input_dir = Path(tmpdir) / "staging"
            output_dir = Path(tmpdir) / "processed"
            input_dir.mkdir()
            input_path = input_dir / "unusual-input.csv"
            output_path = output_dir / "unusual-input-by-Neighborhood.csv"
            input_path.touch()
            neighborhoods_path = Path(tmpdir) / "Neighborhoods.csv"
            neighborhoods_path.touch()
            output_dir.mkdir()
            output_path.write_text("old output", encoding="utf-8")

            def replace_output(source_path, destination_path):
                destination_path.write_text("new output", encoding="utf-8")
                return pd.DataFrame({"neighborhood": ["Central"]}), 0

            with (
                mock.patch.object(passup_neighborhood_merger, "INPUT_DIR", input_dir),
                mock.patch.object(
                    passup_neighborhood_merger,
                    "NEIGHBORHOODS_CSV",
                    neighborhoods_path,
                ),
                mock.patch.object(
                    passup_neighborhood_merger, "OUTPUT_DIR", output_dir
                ),
                mock.patch.object(
                    passup_neighborhood_merger,
                    "match_neighborhoods",
                    side_effect=replace_output,
                ) as match_neighborhoods,
                redirect_stdout(io.StringIO()),
            ):
                passup_neighborhood_merger.main(
                    ["--input-filename", input_path.name]
                )

            match_neighborhoods.assert_called_once_with(input_path, output_path)
            self.assertTrue(output_dir.is_dir())
            self.assertEqual(output_path.read_text(encoding="utf-8"), "new output")

    def test_neighborhood_merger_fails_if_staging_directory_is_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_dir = root / "missing-staging"
            output_dir = root / "processed"

            with (
                mock.patch.object(passup_neighborhood_merger, "INPUT_DIR", input_dir),
                mock.patch.object(passup_neighborhood_merger, "OUTPUT_DIR", output_dir),
                redirect_stdout(io.StringIO()),
            ):
                with self.assertRaises(SystemExit):
                    passup_neighborhood_merger.main(
                        ["--input-filename", "PassUp-Sep-2023.csv"]
                    )

            self.assertTrue(output_dir.is_dir())

    def test_weather_merger_processes_only_the_requested_month(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            daily_dir = root / "daily"
            hourly_dir = root / "hourly"
            output_dir = root / "processed"
            daily_dir.mkdir()
            hourly_dir.mkdir()
            daily_file = "Daily-Weather-Fall-2023.csv"
            pd.DataFrame(
                {
                    "Date": ["2023-09-01", "2023-10-01"],
                    "Snow On Ground (cm)": [1, 2],
                }
            ).to_csv(daily_dir / daily_file, index=False)
            for month in ("Sep", "Oct"):
                month_number = "09" if month == "Sep" else "10"
                pd.DataFrame({"Date": [f"2023-{month_number}-01"]}).to_csv(
                    hourly_dir / f"Hourly-Weather-{month}-2023.csv",
                    index=False,
                )

            with (
                mock.patch.object(weather_merger, "DAILY_INPUT_DIR", daily_dir),
                mock.patch.object(weather_merger, "HOURLY_INPUT_DIR", hourly_dir),
                mock.patch.object(weather_merger, "OUTPUT_DIR", output_dir),
                redirect_stdout(io.StringIO()),
            ):
                weather_merger.main(
                    ["--daily-filename", daily_file, "--month", "9"]
                )

            self.assertTrue(
                (output_dir / "Hourly-Weather-Sep-2023-With-Snow.csv").is_file()
            )
            self.assertFalse(
                (output_dir / "Hourly-Weather-Oct-2023-With-Snow.csv").exists()
            )

    def test_weather_merger_creates_output_directory_and_fails_without_input(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            output_dir = root / "processed"
            with (
                mock.patch.object(
                    weather_merger, "DAILY_INPUT_DIR", root / "missing-daily"
                ),
                mock.patch.object(
                    weather_merger, "HOURLY_INPUT_DIR", root / "missing-hourly"
                ),
                mock.patch.object(weather_merger, "OUTPUT_DIR", output_dir),
                redirect_stdout(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                weather_merger.main(
                    ["--daily-filename", "Daily-Weather-Fall-2023.csv", "--month", "9"]
                )

            self.assertTrue(output_dir.is_dir())


if __name__ == "__main__":
    import unittest

    unittest.main()