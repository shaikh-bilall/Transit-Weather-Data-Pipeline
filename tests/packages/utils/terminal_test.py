"""Tests for when the pipeline's output uses colour."""

import io
import os
import tempfile
import unittest
from unittest import TestCase, mock

from utils import terminal


class Terminal(io.StringIO):
    def isatty(self):
        return True


class TestColour(TestCase):
    def test_plain_when_not_a_terminal(self):
        self.assertEqual(terminal.paint("ok", terminal.GREEN, stream=io.StringIO()), "ok")

    def test_no_color_turns_colour_off(self):
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.assertEqual(terminal.paint("ok", terminal.GREEN, stream=Terminal()), "ok")

    def test_coloured_on_a_terminal(self):
        with mock.patch.dict(os.environ, {"NO_COLOR": ""}):
            painted = terminal.paint("ok", terminal.GREEN, stream=Terminal())
        self.assertEqual(painted, terminal.GREEN + "ok" + terminal.RESET)

    def test_plain_when_the_windows_console_cannot_show_colour(self):
        with (
            mock.patch.dict(os.environ, {"NO_COLOR": ""}),
            mock.patch.object(terminal, "_shows_colour", return_value=False),
        ):
            self.assertEqual(terminal.paint("ok", terminal.GREEN, stream=Terminal()), "ok")

    @unittest.skipUnless(os.name == "nt", "Windows console handles only")
    def test_a_handle_that_is_not_a_console_shows_no_colour(self):
        import msvcrt

        with tempfile.TemporaryFile() as handle:
            os_handle = msvcrt.get_osfhandle(handle.fileno())
            self.assertFalse(terminal._windows_console_shows_colour.__wrapped__(os_handle))
