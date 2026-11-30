"""Tests for the file-based merger command-line interfaces."""

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

import pandas as pd

from support import load_script

weather_merger = load_script("merger/hourly-daily-weather-merger.py")
passup_neighborhood_merger = load_script("merger/passup-neighborhood-merger.py")

MERGER_FILENAMES = (
    (weather_merger, "--daily-filename", "Daily-Weather-Fall-2023.csv"),
    (passup_neighborhood_merger, "--input-filename", "PassUp-Sep-2023.csv"),
)


class TestMergerCli(TestCase):
    def test_merger_directories_use_shared_directory_maps(self):
        self.assertEqual(weather_merger.DAILY_INPUT_DIR, weather_merger.WEATHER_DAILY_DIRS["staging"])
        self.assertEqual(weather_merger.HOURLY_INPUT_DIR, weather_merger.WEATHER_HOURLY_DIRS["staging"])
        self.assertEqual(weather_merger.OUTPUT_DIR, weather_merger.WEATHER_DIRS["processed"])
        self.assertEqual(
            passup_neighborhood_merger.INPUT_DIR, passup_neighborhood_merger.PASSUP_DIRS["staging"]
        )
        self.assertEqual(
            passup_neighborhood_merger.OUTPUT_DIR, passup_neighborhood_merger.PASSUP_DIRS["processed"]
        )
        self.assertEqual(
            passup_neighborhood_merger.NEIGHBORHOODS_CSV,
            passup_neighborhood_merger.NEIGHBORHOOD_DIRS["processed"] / "Neighborhoods.csv",
        )

    def test_named_input_filenames_are_accepted(self):
        for merger, option, filename in MERGER_FILENAMES:
            with self.subTest(merger=merger.__name__):
                config = merger.parse_args([option, filename])
                self.assertEqual(getattr(config, option[2:].replace("-", "_")), filename)

    def test_missing_filenames_are_rejected(self):
        for merger, _option, _filename in MERGER_FILENAMES:
            with self.subTest(merger=merger.__name__), self.assertRaises(SystemExit):
                merger.parse_args([])

    def test_positional_filenames_are_rejected(self):
        for merger, _option, filename in MERGER_FILENAMES:
            with self.subTest(merger=merger.__name__), self.assertRaises(SystemExit):
                merger.parse_args([filename])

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
                mock.patch.object(passup_neighborhood_merger, "NEIGHBORHOODS_CSV", neighborhoods_path),
                mock.patch.object(passup_neighborhood_merger, "OUTPUT_DIR", output_dir),
                mock.patch.object(
                    passup_neighborhood_merger, "match_neighborhoods", side_effect=replace_output
                ) as match_neighborhoods,
                redirect_stdout(io.StringIO()),
            ):
                passup_neighborhood_merger.main(["--input-filename", input_path.name])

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
                    passup_neighborhood_merger.main(["--input-filename", "PassUp-Sep-2023.csv"])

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
                {"Date": ["2023-09-01", "2023-10-01"], "Snow On Ground (cm)": [1, 2]}
            ).to_csv(daily_dir / daily_file, index=False)
            for month, month_number in (("Sep", "09"), ("Oct", "10")):
                pd.DataFrame({"Date": [f"2023-{month_number}-01"]}).to_csv(
                    hourly_dir / f"Hourly-Weather-{month}-2023.csv", index=False
                )

            with (
                mock.patch.object(weather_merger, "DAILY_INPUT_DIR", daily_dir),
                mock.patch.object(weather_merger, "HOURLY_INPUT_DIR", hourly_dir),
                mock.patch.object(weather_merger, "OUTPUT_DIR", output_dir),
                redirect_stdout(io.StringIO()),
            ):
                weather_merger.main(["--daily-filename", daily_file, "--month", "9"])

            self.assertTrue((output_dir / "Hourly-Weather-Sep-2023-With-Snow.csv").is_file())
            self.assertFalse((output_dir / "Hourly-Weather-Oct-2023-With-Snow.csv").exists())

    def test_weather_merger_creates_output_directory_and_fails_without_input(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            output_dir = root / "processed"
            with (
                mock.patch.object(weather_merger, "DAILY_INPUT_DIR", root / "missing-daily"),
                mock.patch.object(weather_merger, "HOURLY_INPUT_DIR", root / "missing-hourly"),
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
