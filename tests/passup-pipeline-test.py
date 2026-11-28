"""Tests for the academic-year pass-up pipeline."""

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
    / "passup-pipeline.py"
)
_spec = importlib.util.spec_from_file_location("passup_pipeline", _pipeline_file)
passup_pipeline = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = passup_pipeline
_spec.loader.exec_module(passup_pipeline)


class TestPassupPipeline(TestCase):
    def test_academic_year_months_cross_calendar_years(self):
        self.assertEqual(
            passup_pipeline.get_academic_year_months(2023),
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

    def test_main_downloads_neighborhood_and_passups_then_cleans_and_merges(self):
        with (
            mock.patch.object(
                passup_pipeline.subprocess,
                "run",
                return_value=mock.Mock(returncode=0),
            ) as run,
            mock.patch.object(
                passup_pipeline, "find_source_file", return_value=Path("source.csv")
            ),
            mock.patch.object(passup_pipeline, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = passup_pipeline.main(["2023"])

        package_dir = _project_root / "src" / "transit-weather-data-pipeline"
        neighborhood_downloader = (
            package_dir / "downloader" / "neighborhood-download.py"
        )
        downloader = package_dir / "downloader" / "passup-download.py"
        cleaner = package_dir / "cleaner" / "passup-cleaner.py"
        merger = package_dir / "cleaner" / "passup-neighborhood-merger.py"
        expected = [
            [sys.executable, str(neighborhood_downloader)],
            [sys.executable, str(downloader), "--year", "2023"],
        ]
        for year, month in passup_pipeline.get_academic_year_months(2023):
            abbreviation = passup_pipeline.MONTH_ABBR[month]
            expected.extend(
                [
                    [
                        sys.executable,
                        str(cleaner),
                        "--year",
                        str(year),
                        "--month",
                        str(month),
                    ],
                    [
                        sys.executable,
                        str(merger),
                        "--input-filename",
                        f"PassUp-{abbreviation}-{year}.csv",
                    ],
                ]
            )

        self.assertEqual(result, 0)
        self.assertEqual([call.args[0] for call in run.call_args_list], expected)
        self.assertTrue(
            all(call.kwargs["cwd"] == _project_root for call in run.call_args_list)
        )

    def test_main_skips_monthly_steps_after_failed_download(self):
        with (
            mock.patch.object(
                passup_pipeline.subprocess,
                "run",
                side_effect=[mock.Mock(returncode=0), mock.Mock(returncode=1)],
            ) as run,
            mock.patch.object(passup_pipeline, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = passup_pipeline.main(["2023"])

        self.assertEqual(result, 1)
        self.assertEqual(run.call_count, 2)

    def test_main_skips_neighborhood_merges_when_dataset_is_missing(self):
        original_require_file = passup_pipeline.require_file
        missing_path = Path("missing-neighborhood-dir") / "Neighborhoods.csv"

        def require_file(path, label):
            if path == missing_path:
                return original_require_file(path, label)
            return True

        with (
            mock.patch.object(
                passup_pipeline.subprocess,
                "run",
                return_value=mock.Mock(returncode=0),
            ) as run,
            mock.patch.object(
                passup_pipeline, "find_source_file", return_value=Path("source.csv")
            ),
            mock.patch.object(
                passup_pipeline, "NEIGHBORHOODS_CSV", missing_path
            ),
            mock.patch.object(passup_pipeline, "require_file", side_effect=require_file),
            redirect_stdout(io.StringIO()) as output,
        ):
            result = passup_pipeline.main(["2023"])

        merger_calls = [
            call
            for call in run.call_args_list
            if Path(call.args[0][1]).name == "passup-neighborhood-merger.py"
        ]
        self.assertEqual(result, 1)
        self.assertEqual(merger_calls, [])
        self.assertIn("Neighborhoods.csv", output.getvalue())
        self.assertIn("required directory not found", output.getvalue())


if __name__ == "__main__":
    import unittest

    unittest.main()