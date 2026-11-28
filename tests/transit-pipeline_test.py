"""Tests for the academic-year transit pipeline."""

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
    / "transit-pipeline.py"
)
_spec = importlib.util.spec_from_file_location("transit_pipeline", _pipeline_file)
transit_pipeline = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = transit_pipeline
_spec.loader.exec_module(transit_pipeline)


class TestTransitPipeline(TestCase):
    def test_academic_year_months_cross_calendar_years(self):
        self.assertEqual(
            transit_pipeline.get_academic_year_months(2023),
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
                transit_pipeline.subprocess,
                "run",
                return_value=mock.Mock(returncode=0),
            ) as run,
            mock.patch.object(transit_pipeline, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = transit_pipeline.main(["2023"])

        downloader = (
            _project_root
            / "src"
            / "transit-weather-data-pipeline"
            / "downloader"
            / "monthly-transit-download.py"
        )
        cleaner = (
            _project_root
            / "src"
            / "transit-weather-data-pipeline"
            / "cleaner"
            / "transit-cleaner.py"
        )
        expected_commands = []
        for year, month in transit_pipeline.get_academic_year_months(2023):
            expected_commands.extend(
                [
                    [
                        sys.executable,
                        str(downloader),
                        "--year",
                        str(year),
                        "--month",
                        str(month),
                    ],
                    [
                        sys.executable,
                        str(cleaner),
                        "--input-filename",
                        f"on_time_performance_{year}_{month:02d}.csv",
                    ],
                ]
            )

        self.assertEqual(result, 0)
        self.assertEqual([call.args[0] for call in run.call_args_list], expected_commands)
        self.assertTrue(
            all(call.kwargs["cwd"] == _project_root for call in run.call_args_list)
        )

    def test_main_skips_cleaner_after_failed_download_and_continues(self):
        with (
            mock.patch.object(
                transit_pipeline.subprocess,
                "run",
                side_effect=[mock.Mock(returncode=1)]
                + [mock.Mock(returncode=0) for _ in range(15)],
            ) as run,
            mock.patch.object(transit_pipeline, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = transit_pipeline.main(["2023"])

        self.assertEqual(result, 1)
        self.assertEqual(run.call_count, 15)
        self.assertEqual(
            Path(run.call_args_list[1].args[0][1]).name,
            "monthly-transit-download.py",
        )

    def test_main_skips_cleaner_when_downloader_did_not_create_input_file(self):
        with (
            mock.patch.object(
                transit_pipeline.subprocess,
                "run",
                return_value=mock.Mock(returncode=0),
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
            if Path(call.args[0][1]).name == "transit-cleaner.py"
        ]
        self.assertEqual(result, 1)
        self.assertEqual(cleaner_calls, [])
        self.assertIn("required directory not found", output.getvalue())


if __name__ == "__main__":
    import unittest

    unittest.main()