"""Tests for the academic-year routes exporter."""

import io
from contextlib import redirect_stdout
from unittest import TestCase, mock

from support import load_script
from utils import files

pipeline = load_script("exporter/routes-pipeline.py")


class TestRoutesPipeline(TestCase):
    def run_main(self, statuses=(0, 0), files_exist=True):
        calls = []
        statuses = list(statuses)

        def fake_run(script, arguments):
            calls.append((script.name, tuple(arguments)))
            return None if statuses.pop(0) == 0 else "boom"

        output = io.StringIO()
        with (
            mock.patch.object(pipeline, "run_script", side_effect=fake_run),
            mock.patch.object(files, "require_file", return_value=files_exist),
            redirect_stdout(output),
        ):
            result = pipeline.main(["2023"])
        return result, calls, output.getvalue()

    def test_downloads_then_cleans_the_years_routes(self):
        result, calls, output = self.run_main()
        self.assertEqual(result, 0)
        self.assertEqual(calls, [
            ("route-download.py", ("--year", "2023")),
            ("route-cleaner.py", ("--year", "2023")),
        ])
        self.assertEqual(output, "Routes Pipeline Success: academic year 2023-2024 processed successfully.\n")

    def test_failed_download_skips_the_clean(self):
        result, calls, output = self.run_main(statuses=(1,))
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(output, "Routes Pipeline Failure: academic year 2023-2024 failed at download: boom\n")

    def test_missing_output_is_a_failure(self):
        result, calls, output = self.run_main(files_exist=False)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("Routes-2023.csv", output)


if __name__ == "__main__":
    import unittest

    unittest.main()
