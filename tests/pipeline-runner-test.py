"""Tests for cleaner execution in the pipeline runner."""

import importlib.util
import io
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

_project_root = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "pipeline_main", _project_root / "src" / "main.py"
)
pipeline_main = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = pipeline_main
_spec.loader.exec_module(pipeline_main)


class TestSnapshotFileMetadata(TestCase):
    def test_missing_directory_returns_empty_snapshot(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            missing_directory = Path(tmpdir) / "missing"

            self.assertEqual(
                pipeline_main.snapshot_file_metadata(missing_directory), {}
            )

    def test_snapshot_contains_file_size_and_modification_time(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            directory = Path(tmpdir)
            file_path = directory / "snapshot.txt"
            file_path.write_text("snapshot", encoding="utf-8")

            expected_metadata = (
                file_path.stat().st_size,
                file_path.stat().st_mtime_ns,
            )
            self.assertEqual(
                pipeline_main.snapshot_file_metadata(directory),
                {file_path: expected_metadata},
            )


class TestPipelineCleanerOverwrite(TestCase):
    def test_data_directory_aliases_use_shared_directory_maps(self):
        self.assertEqual(
            pipeline_main.RAW_WEATHER_DAILY,
            pipeline_main.WEATHER_DAILY_DIRS["raw"],
        )
        self.assertEqual(
            pipeline_main.STAGING_WEATHER_HOURLY,
            pipeline_main.WEATHER_HOURLY_DIRS["staging"],
        )
        self.assertEqual(
            pipeline_main.PROCESSED_TRANSIT,
            pipeline_main.TRANSIT_DIRS["processed"],
        )

    def test_existing_monthly_outputs_do_not_skip_cleaners(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_daily_dir = root / "raw-daily"
            raw_hourly_dir = root / "raw-hourly"
            staging_daily_dir = root / "staging-daily"
            staging_hourly_dir = root / "staging-hourly"
            processed_dir = root / "processed"
            for directory in (
                raw_daily_dir,
                raw_hourly_dir,
                staging_daily_dir,
                staging_hourly_dir,
                processed_dir,
            ):
                directory.mkdir()

            (raw_daily_dir / "en_climate_daily_MB_502S001_2023_P1D.csv").touch()
            (
                raw_hourly_dir
                / "en_climate_hourly_MB_502S001_09-2023_P1H.csv"
            ).touch()
            (staging_daily_dir / "Daily-Weather-Fall-2023.csv").touch()
            (staging_hourly_dir / "Hourly-Weather-Sep-2023.csv").touch()
            final_output = (
                processed_dir / "Hourly-Weather-Sep-2023-With-Snow.csv"
            )
            final_output.touch()

            with (
                mock.patch.object(
                    pipeline_main, "RAW_WEATHER_DAILY", raw_daily_dir
                ),
                mock.patch.object(
                    pipeline_main, "RAW_WEATHER_HOURLY", raw_hourly_dir
                ),
                mock.patch.object(
                    pipeline_main, "STAGING_WEATHER_DAILY", staging_daily_dir
                ),
                mock.patch.object(
                    pipeline_main, "STAGING_WEATHER_HOURLY", staging_hourly_dir
                ),
                mock.patch.object(
                    pipeline_main, "PROCESSED_WEATHER", processed_dir
                ),
                mock.patch.object(
                    pipeline_main, "run_script", return_value=True
                ) as run_script,
                redirect_stdout(io.StringIO()),
            ):
                report = pipeline_main.RunReport("Weather test")
                pipeline_main.run_weather_month(2023, 9, report)

            called_scripts = [
                call.args[0].name for call in run_script.call_args_list
            ]
            self.assertEqual(
                called_scripts,
                [
                    "daily-weather-download.py",
                    "hourly-weather-download.py",
                    "daily-weather-cleaner.py",
                    "hourly-weather-cleaner.py",
                    "hourly-daily-weather-merger.py",
                ],
            )


class TestTransitAcademicPipeline(TestCase):
    def test_academic_year_uses_transit_pipeline_exporter(self):
        with mock.patch.object(
            pipeline_main, "run_script", return_value=True
        ) as run_script:
            report = pipeline_main.RunReport("Transit test")
            pipeline_main.run_transit_academic(2023, report)

        self.assertEqual(run_script.call_args.args[0].name, "transit-pipeline.py")
        self.assertEqual(run_script.call_args.args[1], ["2023"])
        self.assertEqual(report.failures, [])


class TestWeatherAcademicPipeline(TestCase):
    def test_academic_year_uses_weather_pipeline_exporter(self):
        with mock.patch.object(
            pipeline_main, "run_script", return_value=True
        ) as run_script:
            report = pipeline_main.RunReport("Weather test")
            pipeline_main.run_weather_academic(2023, report)

        self.assertEqual(run_script.call_args.args[0].name, "weather-pipeline.py")
        self.assertEqual(run_script.call_args.args[1], ["2023"])
        self.assertEqual(report.failures, [])
        self.assertEqual(len(report.final_files), 8)


class TestPassupAcademicPipeline(TestCase):
    def test_academic_year_uses_passup_pipeline_exporter(self):
        with mock.patch.object(
            pipeline_main, "run_script", return_value=True
        ) as run_script:
            report = pipeline_main.RunReport("Pass-up test")
            pipeline_main.run_passup(2023, report)

        self.assertEqual(run_script.call_args.args[0].name, "passup-pipeline.py")
        self.assertEqual(run_script.call_args.args[1], ["2023"])
        self.assertEqual(report.failures, [])
        self.assertEqual(len(report.final_files), 8)
        self.assertTrue(
            all(path.parent == pipeline_main.PROCESSED_PASSUP for path in report.final_files)
        )


class TestYearRangeFlows(TestCase):
    def test_parse_year_range_returns_inclusive_endpoints(self):
        self.assertEqual(pipeline_main.parse_year_range("2022-2024"), (2022, 2024))

    def test_parse_year_range_rejects_bad_or_reversed_ranges(self):
        for value in ("2022", "22-2024", "2022/2024", "2024-2022"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                pipeline_main.parse_year_range(value)

    def test_ask_year_range_retries_invalid_input(self):
        with (
            mock.patch.object(
                pipeline_main, "ask", side_effect=["2022 to 2024", "2022-2024"]
            ),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(pipeline_main.ask_year_range(), (2022, 2024))

    def test_exporters_run_in_order_for_each_year(self):
        with mock.patch.object(pipeline_main, "run_script", return_value=True) as run_script:
            pipeline_main.run_exporters(2022, 2024)

        self.assertEqual(
            [(call.args[0].name, call.args[1]) for call in run_script.call_args_list],
            [
                ("static-csv-pipeline.py", []),
                ("transit-pipeline.py", ["2022"]),
                ("transit-pipeline.py", ["2023"]),
                ("transit-pipeline.py", ["2024"]),
                ("weather-pipeline.py", ["2022"]),
                ("weather-pipeline.py", ["2023"]),
                ("weather-pipeline.py", ["2024"]),
                ("passup-pipeline.py", ["2022"]),
                ("passup-pipeline.py", ["2023"]),
                ("passup-pipeline.py", ["2024"]),
            ],
        )

    def test_suite_continues_after_a_script_fails(self):
        with mock.patch.object(
            pipeline_main, "run_script", side_effect=[False, True, True]
        ) as run_script, redirect_stdout(io.StringIO()):
            result = pipeline_main.run_script_suite(
                "Test",
                [
                    ("First", Path("first.py"), False),
                    ("Second", Path("second.py"), True),
                ],
                2022,
                2023,
            )

        self.assertFalse(result)
        self.assertEqual(run_script.call_count, 3)

    def test_validators_run_in_order_for_each_year(self):
        with mock.patch.object(pipeline_main, "run_script", return_value=True) as run_script:
            pipeline_main.run_validators(2022, 2024)

        self.assertEqual(
            [(call.args[0].name, call.args[1]) for call in run_script.call_args_list],
            [
                ("static-csv-validator.py", []),
                ("transit-validator.py", ["2022"]),
                ("transit-validator.py", ["2023"]),
                ("transit-validator.py", ["2024"]),
                ("weather-validator.py", ["2022"]),
                ("weather-validator.py", ["2023"]),
                ("weather-validator.py", ["2024"]),
                ("passup-validator.py", ["2022"]),
                ("passup-validator.py", ["2023"]),
                ("passup-validator.py", ["2024"]),
            ],
        )

    def test_download_flow_dispatches_the_entered_range(self):
        with (
            mock.patch.object(pipeline_main, "ask_year_range", return_value=(2022, 2024)),
            mock.patch.object(pipeline_main, "run_exporters") as run_exporters,
        ):
            pipeline_main.download_flow()

        run_exporters.assert_called_once_with(2022, 2024)

    def test_validation_flow_dispatches_the_entered_range(self):
        with (
            mock.patch.object(pipeline_main, "ask_year_range", return_value=(2022, 2024)),
            mock.patch.object(pipeline_main, "run_validators") as run_validators,
        ):
            pipeline_main.validation_flow()

        run_validators.assert_called_once_with(2022, 2024)

    def test_main_dispatches_download_validation_and_help_choices(self):
        output = io.StringIO()
        with (
            mock.patch.object(
                pipeline_main,
                "ask",
                side_effect=["d", "v", "h", "q"],
            ),
            mock.patch.object(pipeline_main, "download_flow") as download_flow,
            mock.patch.object(pipeline_main, "validation_flow") as validation_flow,
            redirect_stdout(output),
        ):
            result = pipeline_main.main()

        self.assertEqual(result, 0)
        download_flow.assert_called_once_with()
        validation_flow.assert_called_once_with()
        self.assertIn("[d] Download data", output.getvalue())
        self.assertIn("[v] Validate data", output.getvalue())
        self.assertIn("[h] Help", output.getvalue())
        self.assertIn("[q] Quit", output.getvalue())
        self.assertIn("Download\n", output.getvalue())
        self.assertIn("Validation\n", output.getvalue())
        self.assertIn("Year range", output.getvalue())

    def test_runner_downloads_and_cleans_requested_year(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_dir = root / "raw-passup"
            staging_dir = root / "staging-passup"
            processed_dir = root / "processed-passup"
            snapshot = raw_dir / "Transit_Pass-ups_20261128.csv"
            staging_output = staging_dir / "PassUp-Jul-2023.csv"
            output = processed_dir / "PassUp-Jul-2023-by-Neighborhood.csv"

            def run_script(script, args, label):
                if script.name == "passup-download.py":
                    raw_dir.mkdir(parents=True)
                    snapshot.touch()
                elif script.name == "passup-cleaner.py":
                    staging_dir.mkdir(parents=True)
                    staging_output.touch()
                elif script.name == "passup-neighborhood-merger.py":
                    processed_dir.mkdir(parents=True)
                    output.touch()
                return True

            with (
                mock.patch.object(pipeline_main, "RAW_PASSUP", raw_dir),
                mock.patch.object(pipeline_main, "STAGING_PASSUP", staging_dir),
                mock.patch.object(pipeline_main, "PROCESSED_PASSUP", processed_dir),
                mock.patch.object(
                    pipeline_main, "run_script", side_effect=run_script
                ) as run,
            ):
                report = pipeline_main.RunReport("Pass-up test")
                pipeline_main.run_passup(2023, report, month=7)

            self.assertEqual(
                [call.args[1] for call in run.call_args_list],
                [
                    ["--year", "2023", "--month", "7"],
                    ["--year", "2023", "--month", "7"],
                    ["--input-filename", "PassUp-Jul-2023.csv"],
                ],
            )
            self.assertEqual(report.final_files, [output])
            self.assertEqual(report.supporting_files, [snapshot, staging_output])
            self.assertEqual(report.failures, [])


if __name__ == "__main__":
    import unittest

    unittest.main()