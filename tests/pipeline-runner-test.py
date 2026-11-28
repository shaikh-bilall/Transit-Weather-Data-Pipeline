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


class TestPipelineCleanerOverwrite(TestCase):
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
            {"w": "weather", "t": "transit", "p": "passup", "b": "both"},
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
        self.assertEqual(run_passup.call_args.kwargs, {"end_year": 2024})

    def test_runner_downloads_and_cleans_requested_year(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_dir = root / "raw-passup"
            staging_dir = root / "staging-passup"
            snapshot = raw_dir / "Transit_Pass-ups_20261128.csv"
            output = staging_dir / "PassUp-2023.csv"

            def run_script(script, args, label):
                if script.name == "passup-download.py":
                    raw_dir.mkdir(parents=True)
                    snapshot.touch()
                elif script.name == "passup-cleaner.py":
                    staging_dir.mkdir(parents=True)
                    output.touch()
                return True

            with (
                mock.patch.object(pipeline_main, "RAW_PASSUP", raw_dir),
                mock.patch.object(pipeline_main, "STAGING_PASSUP", staging_dir),
                mock.patch.object(
                    pipeline_main, "run_script", side_effect=run_script
                ) as run,
            ):
                report = pipeline_main.RunReport("Pass-up test")
                pipeline_main.run_passup(2023, report, month=7)

            self.assertEqual(
                [call.args[1] for call in run.call_args_list],
                [["--year", "2023", "--month", "7"], ["--year", "2023"]],
            )
            self.assertEqual(report.final_files, [output])
            self.assertEqual(report.supporting_files, [snapshot])
            self.assertEqual(report.failures, [])


if __name__ == "__main__":
    import unittest

    unittest.main()