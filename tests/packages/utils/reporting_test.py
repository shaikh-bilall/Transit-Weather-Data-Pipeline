"""Tests for which parts of the pipeline's one-line messages are highlighted."""

import io
import os
from contextlib import redirect_stdout
from unittest import TestCase, mock

from utils import reporting, terminal


class Terminal(io.StringIO):
    def isatty(self):
        return True


def printed_on_a_terminal(report, *args):
    output = Terminal()
    with mock.patch.dict(os.environ, {"NO_COLOR": ""}), redirect_stdout(output):
        report(*args)
    return output.getvalue()


class TestHighlighting(TestCase):
    def test_success_is_green(self):
        self.assertEqual(
            printed_on_a_terminal(reporting.report_success, "Load", "done."),
            f"Load {terminal.GREEN}Success{terminal.RESET}: done.\n",
        )

    def test_failure_is_bold_red(self):
        self.assertEqual(
            printed_on_a_terminal(reporting.report_failure, "Load", "broken."),
            f"Load {terminal.BOLD}{terminal.RED}Failure{terminal.RESET}: broken.\n",
        )

    def test_a_mistake_has_a_red_label_and_a_plain_explanation(self):
        self.assertEqual(
            printed_on_a_terminal(reporting.report_mistake, "Invalid year range", "Enter yyyy-yyyy."),
            f"  {terminal.RED}Invalid year range{terminal.RESET}: Enter yyyy-yyyy.\n",
        )

    def test_a_cancelled_action_is_red(self):
        self.assertEqual(
            printed_on_a_terminal(reporting.report_cancelled),
            f"{terminal.RED}Nothing was changed.{terminal.RESET}\n",
        )

    def test_a_mistake_is_plain_when_not_a_terminal(self):
        output = io.StringIO()
        with redirect_stdout(output):
            reporting.report_mistake("Unknown option", "'x'.")
        self.assertEqual(output.getvalue(), "  Unknown option: 'x'.\n")
