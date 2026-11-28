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


class TestPassupDownloadFlow(TestCase):
    def test_passup_is_available_in_monthly_dataset_menu(self):
        with (
            mock.patch.object(
                pipeline_main,
                "ask_choice",
                side_effect=["passup", "month"],
            ) as ask_choice,
            mock.patch.object(
                pipeline_main,
                "ask_monthly_period",
                return_value=(2023, 7, "passup"),
            ),
            mock.patch.object(pipeline_main, "snapshot_files", return_value={}),
            mock.patch.object(pipeline_main, "run_passup") as run_passup,
            mock.patch.object(pipeline_main, "print_summary"),
        ):
            pipeline_main.download_flow()

        self.assertEqual(
            ask_choice.call_args_list[0].args[1],
            pipeline_main.DOWNLOAD_DATASET_CHOICES,
        )
        self.assertEqual(run_passup.call_args.args[0], 2023)
        self.assertEqual(run_passup.call_args.kwargs, {"month": 7})

    def test_passup_academic_year_requests_both_calendar_years(self):
        with (
            mock.patch.object(
                pipeline_main,
                "ask_choice",
                side_effect=["passup", "academic"],
            ),
            mock.patch.object(pipeline_main, "ask_year", return_value=2023),
            mock.patch.object(pipeline_main, "snapshot_files", return_value={}),
            mock.patch.object(pipeline_main, "run_passup") as run_passup,
            mock.patch.object(pipeline_main, "print_summary"),
        ):
            pipeline_main.download_flow()

        self.assertEqual(run_passup.call_args.args[0], 2023)
        self.assertEqual(run_passup.call_args.kwargs, {})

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