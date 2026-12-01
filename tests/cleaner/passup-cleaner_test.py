"""Tests for the pass-up cleaner."""

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import load_script

passup_cleaner = load_script("cleaner/passup-cleaner.py")


class TestParseArgs(TestCase):
    def test_year_and_month_are_accepted(self):
        config = passup_cleaner.parse_args(
            ["--year", "2023", "--month", "9"]
        )

        self.assertEqual(config.year, 2023)
        self.assertEqual(config.month, 9)

    def test_month_is_required(self):
        with self.assertRaises(SystemExit):
            passup_cleaner.parse_args(["--year", "2023"])

    def test_invalid_month_is_rejected(self):
        with self.assertRaises(SystemExit):
            passup_cleaner.parse_args(
                ["--year", "2023", "--month", "13"]
            )

    def test_output_directory_is_staging_passup(self):
        self.assertEqual(
            passup_cleaner.OUTPUT_DIR,
            passup_cleaner.PASSUP_DIRS["staging"],
        )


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
            passup_cleaner.record_timestamp("09/19/2017 07:14:00 AM").year,
            2017,
        )

    def test_record_year_accepts_slash_date_and_24_hour_time(self):
        self.assertEqual(
            passup_cleaner.record_timestamp("09/19/2017 07:14").year,
            2017,
        )

    def test_twelve_hour_and_iso_timestamps_become_24_hour(self):
        cases = {
            "09/19/2017 07:14:05 PM": "2017-09-19 19:14:05",
            "09/19/2017 12:05 AM": "2017-09-19 00:05:00",
            "2023-01-01T00:01:00.000": "2023-01-01 00:01:00",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                timestamp = passup_cleaner.record_timestamp(source)
                self.assertEqual(timestamp.strftime("%Y-%m-%d %H:%M:%S"), expected)

    def test_timestamp_without_a_time_of_day_is_rejected(self):
        with self.assertRaises(RuntimeError):
            passup_cleaner.record_timestamp("2023-01-01")

    def test_main_finds_download_and_processes_requested_month(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_dir = root / "raw"
            output_dir = root / "processed"
            raw_dir.mkdir()
            (raw_dir / "Transit_Pass-ups_20250101.csv").write_text(
                "Pass-Up ID,Time,Route Number,Route Destination,Location\n"
                'one,09/19/2017 07:14,15,Downtown,"POINT (-97.132 49.807)"\n',
                encoding="utf-8",
            )

            with (
                mock.patch.object(passup_cleaner, "RAW_DIR", raw_dir),
                mock.patch.object(passup_cleaner, "OUTPUT_DIR", output_dir),
                redirect_stdout(output := io.StringIO()),
            ):
                passup_cleaner.main(["--year", "2017", "--month", "9"])

            self.assertEqual(
                output.getvalue(),
                "Pass-up Cleaner Success: "
                "PassUp-Sep-2017.csv was created successfully.\n",
            )
            self.assertEqual(
                (output_dir / "PassUp-Sep-2017.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Date,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "one,2017-09-19,07:14:00,15,Downtown,-97.132,49.807\n",
            )
            self.assertTrue(output_dir.is_dir())

    def test_processes_only_the_requested_month(self):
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

            result = passup_cleaner.clean_passups(input_path, 2023, 1, output_dir)

            self.assertEqual(result, "created")
            self.assertEqual(
                (output_dir / "PassUp-Jan-2023.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Date,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "two,2023-01-01,00:01:00,16,Airport,-97.133,49.808\n",
            )
            self.assertEqual(list(output_dir.iterdir()), [output_dir / "PassUp-Jan-2023.csv"])

    def test_rows_with_missing_required_values_are_excluded(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            output_dir = root / "staging"
            input_path.write_text(
                "Pass-Up ID,Time,Route Number,Route Destination,Location\n"
                'valid,2023-01-01T00:01:00.000,15,Downtown,"POINT (-97.132 49.807)"\n'
                'missing-number,2023-01-02T00:01:00.000,,Downtown,"POINT (-97.132 49.807)"\n'
                'missing-destination,2023-01-03T00:01:00.000,16,,"POINT (-97.132 49.807)"\n'
                'whitespace,2023-01-04T00:01:00.000,   ,Downtown,"POINT (-97.132 49.807)"\n'
                'missing-location,2023-01-05T00:01:00.000,17,Downtown,\n'
                'whitespace-location,2023-01-06T00:01:00.000,18,Downtown,   \n',
                encoding="utf-8",
            )

            passup_cleaner.clean_passups(input_path, 2023, 1, output_dir)

            self.assertEqual(
                (output_dir / "PassUp-Jan-2023.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Date,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "valid,2023-01-01,00:01:00,15,Downtown,-97.132,49.807\n",
            )

    def test_school_routes_are_excluded(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            output_dir = root / "staging"
            input_path.write_text(
                "Pass-Up ID,Time,Route Number,Route Destination,Location\n"
                'regular,2023-01-01T00:01:00.000,15,Downtown,"POINT (-97.132 49.807)"\n'
                'school-upper,2023-01-02T00:01:00.000,S401,School Charter,"POINT (-97.133 49.808)"\n'
                'school-lower,2023-01-03T00:01:00.000,s443,Island Lakes,"POINT (-97.134 49.809)"\n'
                'other,2023-01-04T00:01:00.000,SP1,Special,"POINT (-97.135 49.810)"\n',
                encoding="utf-8",
            )

            passup_cleaner.clean_passups(input_path, 2023, 1, output_dir)

            self.assertEqual(
                (output_dir / "PassUp-Jan-2023.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Date,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "regular,2023-01-01,00:01:00,15,Downtown,-97.132,49.807\n"
                "other,2023-01-04,00:01:00,SP1,Special,-97.135,49.81\n",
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

            passup_cleaner.clean_passups(input_path, 2023, 1, output_dir)

            self.assertEqual(
                (output_dir / "PassUp-Jan-2023.csv").read_text(encoding="utf-8"),
                "Pass-Up ID,Date,Time,Route Number,Route Destination,"
                "Longitude,Latitude,Other\n"
                "one,2023-01-01,00:01:00,15,Downtown,"
                "-97.132,49.807,value\n",
            )

    def test_existing_month_is_replaced(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            output_dir = root / "processed"
            output_dir.mkdir()
            existing = output_dir / "PassUp-Jan-2023.csv"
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

            result = passup_cleaner.clean_passups(input_path, 2023, 1, output_dir)

            self.assertEqual(result, "replaced")
            self.assertEqual(
                existing.read_text(encoding="utf-8"),
                "Pass-Up ID,Date,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "one,2023-01-01,00:01:00,16,Airport,-97.132,49.807\n",
            )
            self.assertFalse((output_dir / "PassUp-Jan-2024.csv").exists())

    def test_missing_time_column_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            input_path = root / "input.csv"
            input_path.write_text("Pass-Up ID\none\n", encoding="utf-8")

            with self.assertRaisesRegex(RuntimeError, "Time"):
                passup_cleaner.clean_passups(input_path, 2023, 1, root / "processed")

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
                passup_cleaner.clean_passups(input_path, 2023, 1, root / "staging")

    def test_missing_raw_directory_fails_loudly(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_dir = root / "missing-raw"
            output_dir = root / "staging"
            output = io.StringIO()
            with (
                mock.patch.object(passup_cleaner, "RAW_DIR", raw_dir),
                mock.patch.object(passup_cleaner, "OUTPUT_DIR", output_dir),
                redirect_stdout(output),
            ):
                with self.assertRaises(SystemExit):
                    passup_cleaner.main(["--year", "2023", "--month", "9"])

            self.assertEqual(
                output.getvalue(),
                f"Pass-up Cleaner Failure: No dated pass-up CSV found in {raw_dir}.\n",
            )
            self.assertFalse(output_dir.exists())


if __name__ == "__main__":
    import unittest

    unittest.main()