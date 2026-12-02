"""Tests for the static CSV pipeline."""

import subprocess
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import PROJECT_ROOT, WORKERS_DIR, load_script
from utils import files

static_csv_pipeline = load_script("exporter/static-csv-pipeline.py")


class TestStaticCsvPipeline(TestCase):
    def test_main_downloads_only_the_neighborhoods(self):
        with (
            mock.patch.object(
                subprocess,
                "run",
                return_value=mock.Mock(returncode=0, stdout="", stderr=""),
            ) as run,
            mock.patch.object(files, "require_file", return_value=True),
            redirect_stdout(io.StringIO()),
        ):
            result = static_csv_pipeline.main()

        workers_dir = WORKERS_DIR
        expected = [
            [
                sys.executable,
                str(workers_dir / "downloader" / "neighborhood-download.py"),
            ],
        ]
        self.assertEqual(result, 0)
        self.assertEqual([call.args[0] for call in run.call_args_list], expected)
        self.assertTrue(
            all(call.kwargs["cwd"] == PROJECT_ROOT for call in run.call_args_list)
        )

    def test_main_fails_when_the_neighborhood_download_fails(self):
        with (
            mock.patch.object(
                subprocess,
                "run",
                return_value=mock.Mock(
                    returncode=1, stdout="Neighborhood Downloader Failure: HTTP 503.\n", stderr=""
                ),
            ),
            mock.patch.object(files, "require_file", return_value=True),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(static_csv_pipeline.main(), 1)
        self.assertEqual(
            output.getvalue(),
            "Static CSV Pipeline Failure: Neighborhoods.csv failed at download: HTTP 503.\n",
        )


if __name__ == "__main__":
    import unittest

    unittest.main()
