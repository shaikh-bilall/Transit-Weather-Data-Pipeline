"""Tests for the academic-year weather pipeline."""

import importlib.util
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

_project_root = Path(__file__).resolve().parent.parent
_pipeline_file = (
    _project_root
    / "src"
    / "transit-weather-data-pipeline"
    / "exporter"
    / "weather-pipeline.py"
)
_spec = importlib.util.spec_from_file_location("weather_pipeline", _pipeline_file)
weather_pipeline = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = weather_pipeline
_spec.loader.exec_module(weather_pipeline)


class TestWeatherPipeline(TestCase):
    def test_academic_year_months_cross_calendar_years(self):
        self.assertEqual(
            weather_pipeline.get_academic_year_months(2023),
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
                weather_pipeline.subprocess,
                "run",
                return_value=mock.Mock(returncode=0),
            ) as run,
            mock.patch.object(
                weather_pipeline, "find_source_file", side_effect=find_source
            ),
            mock.patch.object(weather_pipeline, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = weather_pipeline.main(["2023"])

        package_dir = _project_root / "src" / "transit-weather-data-pipeline"
        downloader_dir = package_dir / "downloader"
        cleaner_dir = package_dir / "cleaner"
        daily_downloader = downloader_dir / "daily-weather-download.py"
        hourly_downloader = downloader_dir / "hourly-weather-download.py"
        daily_cleaner = cleaner_dir / "daily-weather-cleaner.py"
        hourly_cleaner = cleaner_dir / "hourly-weather-cleaner.py"
        merger = package_dir / "merger" / "hourly-daily-weather-merger.py"

        expected = [
            [sys.executable, str(daily_downloader), "--year", "2023"],
            [sys.executable, str(daily_downloader), "--year", "2024"],
        ]
        for year, month in weather_pipeline.get_academic_year_months(2023):
            expected.append(
                [
                    sys.executable,
                    str(hourly_downloader),
                    "--year",
                    str(year),
                    "--month",
                    str(month),
                ]
            )

        for year in (2023, 2024):
            expected.append(
                [
                    sys.executable,
                    str(daily_cleaner),
                    "--input-filename",
                    f"en_climate_daily_MB_502S001_{year}_P1D.csv",
                ]
            )

        for year, month in weather_pipeline.get_academic_year_months(2023):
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

        self.assertEqual(result, 0)
        self.assertEqual([call.args[0] for call in run.call_args_list], expected)
        self.assertTrue(
            all(call.kwargs["cwd"] == _project_root for call in run.call_args_list)
        )

    def test_main_reports_failed_steps_after_attempting_all_steps(self):
        def find_source(directory, pattern):
            return Path(directory) / pattern.replace("*", "MB_502S001")

        with (
            mock.patch.object(
                weather_pipeline.subprocess,
                "run",
                side_effect=[mock.Mock(returncode=1)]
                + [mock.Mock(returncode=0) for _ in range(27)],
            ) as run,
            mock.patch.object(
                weather_pipeline, "find_source_file", side_effect=find_source
            ),
            mock.patch.object(weather_pipeline, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = weather_pipeline.main(["2023"])

        self.assertEqual(result, 1)
        self.assertEqual(run.call_count, 23)

    def test_main_skips_mergers_when_cleaners_did_not_create_staged_files(self):
        def find_source(directory, pattern):
            return Path(directory) / pattern.replace("*", "MB_502S001")

        with (
            mock.patch.object(
                weather_pipeline.subprocess,
                "run",
                return_value=mock.Mock(returncode=0),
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