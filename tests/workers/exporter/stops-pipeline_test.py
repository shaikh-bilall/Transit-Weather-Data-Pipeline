"""Tests for the academic-year stops exporter."""

import io
from contextlib import redirect_stdout
from unittest import TestCase, mock

from support import load_script

pipeline = load_script("exporter/stops-pipeline.py")


class TestStopsPipeline(TestCase):
    def run_main(self, statuses=(0, 0, 0), files_exist=True):
        calls = []
        statuses = list(statuses)

        def fake_run(script, arguments):
            calls.append((script.name, tuple(arguments)))
            return statuses.pop(0)

        output = io.StringIO()
        with (
            mock.patch.object(pipeline, "run_script", side_effect=fake_run),
            mock.patch.object(pipeline, "require_file", return_value=files_exist),
            redirect_stdout(output),
        ):
            result = pipeline.main(["2023"])
        return result, calls, output.getvalue()

    def test_downloads_cleans_then_merges_the_years_stops(self):
        result, calls, output = self.run_main()
        self.assertEqual(result, 0)
        self.assertEqual(calls, [
            ("stops-download.py", ("--year", "2023")),
            ("stops-cleaner.py", ("--year", "2023")),
            ("stop-neighborhood-merger.py", ("--year", "2023")),
        ])
        self.assertIn("Stops Pipeline Success: academic year 2023-2024", output)

    def test_failed_clean_skips_the_merge(self):
        result, calls, output = self.run_main(statuses=(0, 1))
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("Stops clean (2023)", output)

    def test_failed_download_skips_the_merge(self):
        result, calls, output = self.run_main(statuses=(1,))
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("Stops download (2023)", output)

    def test_missing_output_is_a_failure(self):
        result, calls, output = self.run_main(files_exist=False)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("Stops-2023.csv", output)


if __name__ == "__main__":
    import unittest

    unittest.main()
