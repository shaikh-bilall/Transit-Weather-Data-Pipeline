"""Tests for the academic-year transit pipeline."""

import subprocess
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import PROJECT_ROOT, WORKERS_DIR, load_script
from utils import files

transit_pipeline = load_script("exporter/transit-pipeline.py")


def finished(returncode=0):
    return mock.Mock(returncode=returncode, stdout="", stderr="")


def script_name(call):
    return Path(call.args[0][1]).name


class TestTransitPipeline(TestCase):
    def test_academic_year_months_cross_calendar_years(self):
        self.assertEqual(
            transit_pipeline.academic_year_months(2023),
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

    def test_main_runs_downloader_and_cleaner_for_every_month(self):
        with (
            mock.patch.object(
                subprocess,
                "run",
                return_value=finished(),
            ) as run,
            mock.patch.object(files, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = transit_pipeline.main(["2023"])

        downloader = WORKERS_DIR / "downloader" / "monthly-transit-download.py"
        cleaner = WORKERS_DIR / "cleaner" / "transit-cleaner.py"
        months = transit_pipeline.academic_year_months(2023)
        expected_downloads = [
            [sys.executable, str(downloader), "--year", str(year), "--month", str(month)]
            for year, month in months
        ]
        expected_cleans = [
            [
                sys.executable,
                str(cleaner),
                "--input-filename",
                f"on_time_performance_{year}_{month:02d}.csv",
            ]
            for year, month in months
        ]
        commands = [call.args[0] for call in run.call_args_list]

        self.assertEqual(result, 0)
        # Downloads run at the same time, so they finish in any order, all before cleaning.
        self.assertCountEqual(commands[: len(months)], expected_downloads)
        self.assertEqual(commands[len(months) :], expected_cleans)
        self.assertTrue(
            all(call.kwargs["cwd"] == PROJECT_ROOT for call in run.call_args_list)
        )

    def test_main_skips_cleaner_after_failed_download_and_continues(self):
        with (
            mock.patch.object(
                subprocess,
                "run",
                side_effect=lambda command, **_: finished(
                    1 if command[2:] == ["--year", "2023", "--month", "9"] else 0
                ),
            ) as run,
            mock.patch.object(files, "require_file", return_value=True),
            redirect_stdout(io.StringIO()) as output,
        ):
            result = transit_pipeline.main(["2023"])

        cleaned = [
            call.args[0][-1] for call in run.call_args_list if script_name(call) == "transit-cleaner.py"
        ]
        self.assertEqual(result, 1)
        self.assertEqual(run.call_count, 15)
        self.assertNotIn("on_time_performance_2023_09.csv", cleaned)
        self.assertEqual(len(cleaned), 7)
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 8)
        self.assertEqual(lines[0], "Transit Pipeline Failure: Sep-2023 failed at download: exited with code 1.")
        self.assertEqual(lines[1], "Transit Pipeline Success: Oct-2023 processed successfully.")

    def test_main_skips_cleaner_when_downloader_did_not_create_input_file(self):
        with (
            mock.patch.object(
                subprocess,
                "run",
                return_value=finished(),
            ) as run,
            mock.patch.object(
                transit_pipeline, "STAGING_DIR", Path("missing-transit-staging")
            ),
            mock.patch.object(transit_pipeline.Path, "is_file", return_value=False),
            redirect_stdout(io.StringIO()) as output,
        ):
            result = transit_pipeline.main(["2023"])

        cleaner_calls = [
            call
            for call in run.call_args_list
            if script_name(call) == "transit-cleaner.py"
        ]
        self.assertEqual(result, 1)
        self.assertEqual(cleaner_calls, [])
        self.assertIn("required directory not found", output.getvalue())


if __name__ == "__main__":
    import unittest

    unittest.main()