"""Tests for the static CSV pipeline."""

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
    / "static-csv-pipeline.py"
)
_spec = importlib.util.spec_from_file_location("static_csv_pipeline", _pipeline_file)
static_csv_pipeline = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = static_csv_pipeline
_spec.loader.exec_module(static_csv_pipeline)


class TestStaticCsvPipeline(TestCase):
    def test_main_downloads_static_datasets_then_merges(self):
        with (
            mock.patch.object(
                static_csv_pipeline.subprocess,
                "run",
                return_value=mock.Mock(returncode=0),
            ) as run,
            mock.patch.object(static_csv_pipeline, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = static_csv_pipeline.main()

        package_dir = _project_root / "src" / "transit-weather-data-pipeline"
        expected = [
            [
                sys.executable,
                str(package_dir / "downloader" / "download-static-data.py"),
            ],
            [
                sys.executable,
                str(package_dir / "downloader" / "neighborhood-download.py"),
            ],
            [sys.executable, str(package_dir / "downloader" / "stops-download.py")],
            [sys.executable, str(package_dir / "downloader" / "route-download.py")],
            [sys.executable, str(package_dir / "cleaner" / "route-cleaner.py")],
            [
                sys.executable,
                str(package_dir / "cleaner" / "stop-neighborhood-merger.py"),
            ],
        ]
        self.assertEqual(result, 0)
        self.assertEqual([call.args[0] for call in run.call_args_list], expected)
        self.assertEqual(
            static_csv_pipeline.STOPS_CSV,
            static_csv_pipeline.STOPS_DIRS["staging"] / "Stops.csv",
        )
        self.assertTrue(
            all(call.kwargs["cwd"] == _project_root for call in run.call_args_list)
        )

    def test_main_skips_merge_when_a_download_fails(self):
        with (
            mock.patch.object(
                static_csv_pipeline.subprocess,
                "run",
                side_effect=[
                    mock.Mock(returncode=0),
                    mock.Mock(returncode=0),
                    mock.Mock(returncode=1),
                    mock.Mock(returncode=0),
                    mock.Mock(returncode=0),
                ],
            ) as run,
            mock.patch.object(static_csv_pipeline, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = static_csv_pipeline.main()

        self.assertEqual(result, 1)
        self.assertEqual(run.call_count, 5)


if __name__ == "__main__":
    import unittest

    unittest.main()