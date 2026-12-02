"""Tests for the academic-year weather pipeline."""

import subprocess
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import PROJECT_ROOT, WORKERS_DIR, load_script
from utils import files

weather_pipeline = load_script("exporter/weather-pipeline.py")


def finished(returncode=0):
    return mock.Mock(returncode=returncode, stdout="", stderr="")


class TestWeatherPipeline(TestCase):
    def test_academic_year_months_cross_calendar_years(self):
        self.assertEqual(
            weather_pipeline.academic_year_months(2023),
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

    def test_main_downloads_and_processes_each_academic_year_period(self):
        def find_source(directory, pattern):
            return Path(directory) / pattern.replace("*", "MB_502S001")

        with (
            mock.patch.object(
                subprocess,
                "run",
                return_value=finished(),
            ) as run,
            mock.patch.object(
                weather_pipeline, "find_source_file", side_effect=find_source
            ),
            mock.patch.object(files, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = weather_pipeline.main(["2023"])

        workers_dir = WORKERS_DIR
        downloader_dir = workers_dir / "downloader"
        cleaner_dir = workers_dir / "cleaner"
        daily_downloader = downloader_dir / "daily-weather-download.py"
        hourly_downloader = downloader_dir / "hourly-weather-download.py"
        daily_cleaner = cleaner_dir / "daily-weather-cleaner.py"
        hourly_cleaner = cleaner_dir / "hourly-weather-cleaner.py"
        merger = workers_dir / "merger" / "hourly-daily-weather-merger.py"

        downloads = [
            [sys.executable, str(daily_downloader), "--year", "2023"],
            [sys.executable, str(daily_downloader), "--year", "2024"],
        ]
        for year, month in weather_pipeline.academic_year_months(2023):
            downloads.append(
                [
                    sys.executable,
                    str(hourly_downloader),
                    "--year",
                    str(year),
                    "--month",
                    str(month),
                ]
            )

        expected = []
        for year in (2023, 2024):
            expected.append(
                [
                    sys.executable,
                    str(daily_cleaner),
                    "--input-filename",
                    f"en_climate_daily_MB_502S001_{year}_P1D.csv",
                ]
            )

        for year, month in weather_pipeline.academic_year_months(2023):
            daily_year = 2023 if month >= 9 else 2024
            season = "Fall" if month >= 9 else "Winter"
            expected.extend(
                [
                    [
                        sys.executable,
                        str(hourly_cleaner),
                        "--input-filename",
                        f"en_climate_hourly_MB_502S001_{month:02d}-{year}_P1H.csv",
                    ],
                    [
                        sys.executable,
                        str(merger),
                        "--daily-filename",
                        f"Daily-Weather-{season}-{daily_year}.csv",
                        "--month",
                        str(month),
                    ],
                ]
            )

        commands = [call.args[0] for call in run.call_args_list]

        self.assertEqual(result, 0)
        # Downloads run at the same time, so they finish in any order, all before cleaning.
        self.assertCountEqual(commands[: len(downloads)], downloads)
        self.assertEqual(commands[len(downloads) :], expected)
        self.assertTrue(
            all(call.kwargs["cwd"] == PROJECT_ROOT for call in run.call_args_list)
        )

    def test_main_reports_failed_steps_after_attempting_all_steps(self):
        def find_source(directory, pattern):
            return Path(directory) / pattern.replace("*", "MB_502S001")

        with (
            mock.patch.object(
                subprocess,
                "run",
                side_effect=lambda command, **_: finished(
                    1
                    if Path(command[1]).name == "daily-weather-download.py"
                    and command[2:] == ["--year", "2023"]
                    else 0
                ),
            ) as run,
            mock.patch.object(
                weather_pipeline, "find_source_file", side_effect=find_source
            ),
            mock.patch.object(files, "require_file", return_value=True),
            redirect_stdout(io.StringIO()) as output,
        ):
            result = weather_pipeline.main(["2023"])

        self.assertEqual(result, 1)
        self.assertEqual(run.call_count, 23)
        # One line per month: the Fall months take their snow from the failed daily year.
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 8)
        self.assertEqual(
            lines[0], "Weather Pipeline Failure: Sep-2023 failed at daily download: exited with code 1."
        )
        self.assertEqual(lines[4], "Weather Pipeline Success: Jan-2024 processed successfully.")

    def test_main_skips_mergers_when_cleaners_did_not_create_staged_files(self):
        def find_source(directory, pattern):
            return Path(directory) / pattern.replace("*", "MB_502S001")

        with (
            mock.patch.object(
                subprocess,
                "run",
                return_value=finished(),
            ) as run,
            mock.patch.object(
                weather_pipeline, "find_source_file", side_effect=find_source
            ),
            mock.patch.object(weather_pipeline.Path, "is_file", return_value=False),
            redirect_stdout(io.StringIO()),
        ):
            result = weather_pipeline.main(["2023"])

        merger_calls = [
            call
            for call in run.call_args_list
            if Path(call.args[0][1]).name == "hourly-daily-weather-merger.py"
        ]
        self.assertEqual(result, 1)
        self.assertEqual(merger_calls, [])


if __name__ == "__main__":
    import unittest

    unittest.main()