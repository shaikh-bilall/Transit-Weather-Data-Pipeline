"""Tests for the academic-year data/db/ exporter."""

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from db_support import MONTHS, load_script

pipeline = load_script("exporter/db-csv-pipeline.py")


class TestDbCsvPipeline(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.passup_dir = Path(self.temp_dir.name)
        for year, month in MONTHS:
            name = f"PassUp-{pipeline.MONTH_ABBR[month]}-{year}-Route-Resolved.csv"
            (self.passup_dir / name).write_text("x\n", encoding="utf-8")
        self.patch = mock.patch.dict(pipeline.PASSUP_DIRS, {"processed": self.passup_dir})
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp_dir.cleanup()

    def run_main(self, statuses=None):
        statuses = statuses or {}
        calls = []

        def fake_run(script, arguments, label):
            calls.append((script.name, tuple(arguments)))
            return statuses.get((script.name, tuple(arguments)), 0)

        output = io.StringIO()
        with mock.patch.object(pipeline, "run_script", side_effect=fake_run), redirect_stdout(output):
            result = pipeline.main(["2023"])
        return result, calls, output.getvalue()

    def test_runs_static_then_monthly_tables_then_passups(self):
        result, calls, output = self.run_main()
        self.assertEqual(result, 0)
        self.assertEqual(calls[0], ("db-static-writer.py", ()))
        monthly = [c for c in calls[1:17]]
        self.assertEqual(
            monthly[:2],
            [("db-weather-writer.py", ("--year", "2023", "--month", "9")),
             ("db-transit-writer.py", ("--year", "2023", "--month", "9"))],
        )
        self.assertEqual(
            calls[17:19],
            [("passup-route-normalizer.py", ("--year", "2023", "--month", "9")),
             ("db-passup-writer.py", ("--year", "2023", "--month", "9"))],
        )
        self.assertEqual(len(calls), 1 + 8 * 2 + 8 * 2)
        self.assertIn("Database CSV Pipeline Success", output)

    def test_unresolved_labels_still_write_the_shard_but_fail(self):
        key = ("passup-route-normalizer.py", ("--year", "2023", "--month", "9"))
        result, calls, output = self.run_main({key: pipeline.UNRESOLVED_EXIT_CODE})
        self.assertEqual(result, 1)
        self.assertIn(("db-passup-writer.py", ("--year", "2023", "--month", "9")), calls)
        self.assertIn("route resolution 2023-09 (unresolved labels)", output)

    def test_normalizer_error_skips_that_months_shard(self):
        key = ("passup-route-normalizer.py", ("--year", "2024", "--month", "1"))
        result, calls, _output = self.run_main({key: 1})
        self.assertEqual(result, 1)
        self.assertNotIn(("db-passup-writer.py", ("--year", "2024", "--month", "1")), calls)
        self.assertIn(("db-passup-writer.py", ("--year", "2024", "--month", "2")), calls)

    def test_transit_failure_skips_route_resolution(self):
        key = ("db-transit-writer.py", ("--year", "2023", "--month", "10"))
        result, calls, output = self.run_main({key: 1})
        self.assertEqual(result, 1)
        self.assertFalse(any(name == "passup-route-normalizer.py" for name, _ in calls))
        self.assertIn("Performance 2023-10", output)

    def test_failure_is_one_line(self):
        _result, _calls, output = self.run_main({("db-static-writer.py", ()): 1})
        self.assertEqual(len(output.strip().splitlines()), 1)
        self.assertIn("Database CSV Pipeline Failure: 1 step(s) failed: Database static tables.", output)


if __name__ == "__main__":
    import unittest

    unittest.main()
