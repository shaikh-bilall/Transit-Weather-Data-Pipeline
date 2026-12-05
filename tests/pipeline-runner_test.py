"""Tests for the pipeline CLI dispatcher."""

import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import PROJECT_ROOT, load_script

pipeline_main = load_script(PROJECT_ROOT / "src" / "main.py", "pipeline_main")


class TestYearRangeFlows(TestCase):
    def test_parse_year_range_returns_inclusive_exclusive_endpoints(self):
        self.assertEqual(pipeline_main.parse_year_range("2022-2024"), (2022, 2024))

    def test_parse_year_range_rejects_bad_or_reversed_ranges(self):
        for value in ("2022", "22-2024", "2022/2024", "2024-2022"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                pipeline_main.parse_year_range(value)

    def test_ask_year_range_retries_invalid_input(self):
        with (
            mock.patch.object(
                pipeline_main, "ask", side_effect=["2022 to 2024", "2022-2024"]
            ),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(pipeline_main.ask_year_range(), (2022, 2024))

    def test_exporters_run_in_order_for_each_year(self):
        with mock.patch.object(pipeline_main, "run_script", return_value=True) as run_script:
            pipeline_main.run_exporters(2022, 2024)

        self.assertEqual(
            [(call.args[0].name, call.args[1]) for call in run_script.call_args_list],
            [
                ("static-csv-pipeline.py", []),
                ("stops-pipeline.py", ["2022"]),
                ("stops-pipeline.py", ["2023"]),
                ("routes-pipeline.py", ["2022"]),
                ("routes-pipeline.py", ["2023"]),
                ("transit-pipeline.py", ["2022"]),
                ("transit-pipeline.py", ["2023"]),
                ("weather-pipeline.py", ["2022"]),
                ("weather-pipeline.py", ["2023"]),
                ("passup-pipeline.py", ["2022"]),
                ("passup-pipeline.py", ["2023"]),
                ("db-csv-pipeline.py", ["2022"]),
                ("db-csv-pipeline.py", ["2023"]),
            ],
        )

    def test_single_academic_year_range_excludes_end_year(self):
        with mock.patch.object(
            pipeline_main, "run_script", return_value=True
        ) as run_script:
            pipeline_main.run_exporters(2023, 2024)

        self.assertEqual(
            [(call.args[0].name, call.args[1]) for call in run_script.call_args_list],
            [
                ("static-csv-pipeline.py", []),
                ("stops-pipeline.py", ["2023"]),
                ("routes-pipeline.py", ["2023"]),
                ("transit-pipeline.py", ["2023"]),
                ("weather-pipeline.py", ["2023"]),
                ("passup-pipeline.py", ["2023"]),
                ("db-csv-pipeline.py", ["2023"]),
            ],
        )

    def test_suite_continues_after_a_script_fails(self):
        with mock.patch.object(
            pipeline_main, "run_script", side_effect=[False, True]
        ) as run_script, redirect_stdout(io.StringIO()):
            result = pipeline_main.run_script_suite(
                "Test",
                [
                    ("First", Path("first.py"), False),
                    ("Second", Path("second.py"), True),
                ],
                2022,
                2023,
            )

        self.assertFalse(result)
        self.assertEqual(run_script.call_count, 2)

    def test_validators_run_in_order_for_each_year(self):
        with mock.patch.object(pipeline_main, "run_script", return_value=True) as run_script:
            pipeline_main.run_validators(2022, 2024)

        self.assertEqual(
            [(call.args[0].name, call.args[1]) for call in run_script.call_args_list],
            [
                ("static-csv-validator.py", []),
                ("stops-validator.py", ["2022"]),
                ("stops-validator.py", ["2023"]),
                ("routes-validator.py", ["2022"]),
                ("routes-validator.py", ["2023"]),
                ("transit-validator.py", ["2022"]),
                ("transit-validator.py", ["2023"]),
                ("weather-validator.py", ["2022"]),
                ("weather-validator.py", ["2023"]),
                ("passup-validator.py", ["2022"]),
                ("passup-validator.py", ["2023"]),
                ("db-csv-validator.py", ["2022"]),
                ("db-csv-validator.py", ["2023"]),
            ],
        )

    def test_single_academic_year_validation_excludes_end_year(self):
        with mock.patch.object(
            pipeline_main, "run_script", return_value=True
        ) as run_script:
            pipeline_main.run_validators(2023, 2024)

        self.assertEqual(
            [(call.args[0].name, call.args[1]) for call in run_script.call_args_list],
            [
                ("static-csv-validator.py", []),
                ("stops-validator.py", ["2023"]),
                ("routes-validator.py", ["2023"]),
                ("transit-validator.py", ["2023"]),
                ("weather-validator.py", ["2023"]),
                ("passup-validator.py", ["2023"]),
                ("db-csv-validator.py", ["2023"]),
            ],
        )

    def test_download_flow_dispatches_the_entered_range(self):
        with (
            mock.patch.object(pipeline_main, "ask_year_range", return_value=(2022, 2024)),
            mock.patch.object(pipeline_main, "run_exporters") as run_exporters,
        ):
            pipeline_main.download_flow()

        run_exporters.assert_called_once_with(2022, 2024)

    def test_validation_flow_dispatches_the_entered_range(self):
        with (
            mock.patch.object(pipeline_main, "ask_year_range", return_value=(2022, 2024)),
            mock.patch.object(pipeline_main, "run_validators") as run_validators,
        ):
            pipeline_main.validation_flow()

        run_validators.assert_called_once_with(2022, 2024)

    def test_delete_flow_runs_the_unused_data_deleter_once_confirmed(self):
        output = io.StringIO()
        with (
            mock.patch.object(pipeline_main, "ask", side_effect=["sure", "YES"]),
            mock.patch.object(pipeline_main, "run_script", return_value=True) as run_script,
            redirect_stdout(output),
        ):
            self.assertTrue(pipeline_main.delete_flow())
        self.assertEqual(run_script.call_args.args[:2], (pipeline_main.UNUSED_DATA_DELETER, []))
        self.assertTrue(pipeline_main.UNUSED_DATA_DELETER.is_file())
        self.assertIn("  Invalid answer: Type yes or no.", output.getvalue())

    def test_delete_flow_changes_nothing_when_declined(self):
        output = io.StringIO()
        with (
            mock.patch.object(pipeline_main, "ask", return_value="no"),
            mock.patch.object(pipeline_main, "run_script") as run_script,
            redirect_stdout(output),
        ):
            self.assertFalse(pipeline_main.delete_flow())
        run_script.assert_not_called()
        self.assertIn("Nothing was changed.", output.getvalue())

    def test_a_missing_script_is_reported_as_a_failure(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertFalse(pipeline_main.run_script(Path("missing.py"), [], "Missing"))
        self.assertIn("Missing Failure: script not found: missing.py", output.getvalue())

    def test_delete_needs_the_whole_word(self):
        output = io.StringIO()
        with (
            mock.patch.object(pipeline_main, "ask", side_effect=["x", "del", "DELETE", "q"]),
            mock.patch.object(pipeline_main, "delete_flow") as delete_flow,
            redirect_stdout(output),
        ):
            self.assertEqual(pipeline_main.main(), 0)
        delete_flow.assert_called_once_with()
        self.assertIn("[delete] Delete unused data", output.getvalue())
        self.assertIn("  Unknown option: 'x'. Enter d, v, delete, h, or q.", output.getvalue())
        self.assertIn("Unknown option: 'del'.", output.getvalue())

    def test_an_empty_answer_asks_again_without_showing_the_menu_again(self):
        output = io.StringIO()
        with (
            mock.patch.object(pipeline_main, "ask", side_effect=["", "", "q"]),
            redirect_stdout(output),
        ):
            self.assertEqual(pipeline_main.main(), 0)
        self.assertEqual(output.getvalue().count("[q] Quit"), 1)

    def test_main_dispatches_download_validation_and_help_choices(self):
        output = io.StringIO()
        with (
            mock.patch.object(
                pipeline_main,
                "ask",
                side_effect=["d", "v", "h", "q"],
            ),
            mock.patch.object(pipeline_main, "download_flow") as download_flow,
            mock.patch.object(pipeline_main, "validation_flow") as validation_flow,
            redirect_stdout(output),
        ):
            result = pipeline_main.main()

        self.assertEqual(result, 0)
        download_flow.assert_called_once_with()
        validation_flow.assert_called_once_with()
        self.assertIn("[d] Download data", output.getvalue())
        self.assertIn("[v] Validate data", output.getvalue())
        self.assertIn("[h] Help", output.getvalue())
        self.assertIn("[q] Quit", output.getvalue())
        self.assertIn("Download\n", output.getvalue())
        self.assertIn("Validation\n", output.getvalue())
        self.assertIn("Year range", output.getvalue())
        self.assertIn("data/db/<Table>.csv", output.getvalue())

    def test_every_listed_script_exists(self):
        for script in (
            pipeline_main.EXPORTER_DIR / "db-csv-pipeline.py",
            pipeline_main.EXPORTER_DIR / "stops-pipeline.py",
            pipeline_main.VALIDATOR_DIR / "stops-validator.py",
            pipeline_main.EXPORTER_DIR / "routes-pipeline.py",
            pipeline_main.VALIDATOR_DIR / "routes-validator.py",
            pipeline_main.VALIDATOR_DIR / "db-csv-validator.py",
        ):
            with self.subTest(script=script.name):
                self.assertTrue(script.is_file())

if __name__ == "__main__":
    import unittest

    unittest.main()