"""Tests for the pass-up cleaner."""

import importlib.util
import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

_cleaner_dir = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "cleaner"
)
_spec = importlib.util.spec_from_file_location(
    "passup_cleaner",
    _cleaner_dir / "passup-cleaner.py",
)
passup_cleaner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(passup_cleaner)


class TestParseArgs(TestCase):
    def test_single_year_is_accepted(self):
        config = passup_cleaner.parse_args(["--year", "2023"])

        self.assertEqual(config.years, [2023])

    def test_year_range_is_accepted(self):
        config = passup_cleaner.parse_args(["--year", "2021-2023"])

        self.assertEqual(config.years, [2021, 2022, 2023])

    def test_reversed_year_range_is_rejected(self):
        with self.assertRaises(SystemExit):
            passup_cleaner.parse_args(["--year", "2023-2021"])

    def test_output_directory_is_staging_passup(self):
        expected = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "staging"
            / "passup"
        )

        self.assertEqual(passup_cleaner.OUTPUT_DIR, expected)


class TestFindInputFile(TestCase):
    def test_latest_valid_snapshot_is_selected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            older = raw_dir / "Transit_Pass-ups_20240101.csv"
            latest = raw_dir / "Transit_Pass-ups_20250101.csv"
            older.touch()
            latest.touch()
            (raw_dir / "Transit_Pass-ups_20251340.csv").touch()

            self.assertEqual(passup_cleaner.find_input_file(raw_dir), latest)


class TestCleanPassups(TestCase):
    def test_record_year_accepts_source_timestamp_format(self):
        self.assertEqual(
            passup_cleaner._record_year("09/19/2017 07:14:00 AM"),
            2017,
        )

    def test_main_finds_download_and_processes_requested_year(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_dir = root / "raw"
            output_dir = root / "processed"
            raw_dir.mkdir()
            output_dir.mkdir()
            (raw_dir / "Transit_Pass-ups_20250101.csv").write_text(
                "Pass-Up ID,Time,Route Number,Route Destination,Location\n"
                'one,09/19/2017 07:14:00 AM,15,Downtown,"POINT (-97.132 49.807)"\n',
                encoding="utf-8",
            )

            with (
                mock.patch.object(passup_cleaner, "RAW_DIR", raw_dir),
                mock.patch.object(passup_cleaner, "OUTPUT_DIR", output_dir),
                redirect_stdout(io.StringIO()),
            ):
                passup_cleaner.main(["--year", "2017"])

            self.assertEqual(
                (output_dir / "PassUp-2017.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "one,09/19/2017 07:14:00 AM,15,Downtown,-97.132,49.807\n",
            )

    def test_splits_requested_years_into_separate_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            output_dir = root / "processed"
            input_path.write_text(
                "Pass-Up ID,Time,Route Number,Route Destination,Location\n"
                'one,2022-12-31T23:59:00.000,15,Downtown,"POINT (-97.132 49.807)"\n'
                'two,2023-01-01T00:01:00.000,16,Airport,"POINT (-97.133 49.808)"\n'
                'three,2024-06-01T12:00:00.000,17,University,"POINT (-97.134 49.809)"\n',
                encoding="utf-8",
            )

            result = passup_cleaner.clean_passups(
                input_path, [2022, 2023], output_dir
            )

            self.assertEqual(result, {2022: "created", 2023: "created"})
            self.assertEqual(
                (output_dir / "PassUp-2022.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "one,2022-12-31T23:59:00.000,15,Downtown,-97.132,49.807\n",
            )
            self.assertEqual(
                (output_dir / "PassUp-2023.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "two,2023-01-01T00:01:00.000,16,Airport,-97.133,49.808\n",
            )
            self.assertFalse((output_dir / "PassUp-2024.csv").exists())

    def test_rows_with_null_route_number_or_destination_are_excluded(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            output_dir = root / "staging"
            input_path.write_text(
                "Pass-Up ID,Time,Route Number,Route Destination,Location\n"
                'valid,2023-01-01T00:01:00.000,15,Downtown,"POINT (-97.132 49.807)"\n'
                'missing-number,2023-01-02T00:01:00.000,,Downtown,"POINT (-97.132 49.807)"\n'
                'missing-destination,2023-01-03T00:01:00.000,16,,"POINT (-97.132 49.807)"\n'
                'whitespace,2023-01-04T00:01:00.000,   ,Downtown,"POINT (-97.132 49.807)"\n',
                encoding="utf-8",
            )

            passup_cleaner.clean_passups(input_path, [2023], output_dir)

            self.assertEqual(
                (output_dir / "PassUp-2023.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "valid,2023-01-01T00:01:00.000,15,Downtown,-97.132,49.807\n",
            )

    def test_location_is_replaced_with_longitude_and_latitude(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            output_dir = root / "staging"
            input_path.write_text(
                "Pass-Up ID,Time,Route Number,Route Destination,Location,Other\n"
                "one,2023-01-01T00:01:00.000,15,Downtown,"
                '"POINT (-97.132 49.807)",value\n',
                encoding="utf-8",
            )

            passup_cleaner.clean_passups(input_path, [2023], output_dir)

            self.assertEqual(
                (output_dir / "PassUp-2023.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Time,Route Number,Route Destination,"
                "Longitude,Latitude,Other\n"
                "one,2023-01-01T00:01:00.000,15,Downtown,"
                "-97.132,49.807,value\n",
            )

    def test_existing_year_is_replaced(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            output_dir = root / "processed"
            output_dir.mkdir()
            existing = output_dir / "PassUp-2023.csv"
            existing.write_text(
                "Pass-Up ID,Time\n"
                "keep,2023-01-01T00:01:00.000\n",
                encoding="utf-8",
            )
            input_path.write_text(
                "Pass-Up ID,Time,Route Number,Route Destination,Location\n"
                'one,2023-01-01T00:01:00.000,16,Airport,"POINT (-97.132 49.807)"\n'
                'two,2024-01-01T00:01:00.000,17,University,"POINT (-97.133 49.808)"\n',
                encoding="utf-8",
            )

            result = passup_cleaner.clean_passups(
                input_path, [2023, 2024], output_dir
            )

            self.assertEqual(result, {2023: "replaced", 2024: "created"})
            self.assertEqual(
                existing.read_text(encoding="utf-8"),
                "Pass-Up ID,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "one,2023-01-01T00:01:00.000,16,Airport,-97.132,49.807\n",
            )
            self.assertTrue((output_dir / "PassUp-2024.csv").exists())

    def test_missing_time_column_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            input_path.write_text("Pass-Up ID\none\n", encoding="utf-8")

            with self.assertRaisesRegex(RuntimeError, "Time"):
                passup_cleaner.clean_passups(input_path, [2023], root / "processed")

    def test_missing_location_column_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            input_path.write_text(
                "Pass-Up ID,Time,Route Number,Route Destination\n"
                "one,2023-01-01T00:01:00.000,15,Downtown\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(RuntimeError, "Location"):
                passup_cleaner.clean_passups(input_path, [2023], root / "staging")


if __name__ == "__main__":
    import unittest

    unittest.main()