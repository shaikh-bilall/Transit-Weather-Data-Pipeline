"""Tests for the menu header: the stage pipe and the data/ status line."""

import io
import tempfile
from pathlib import Path
from unittest import TestCase

from support import MONTHS
from utils import banner


class Console(io.StringIO):
    def __init__(self, encoding="utf-8", tty=False):
        super().__init__()
        self._encoding = encoding
        self._tty = tty

    @property
    def encoding(self):
        return self._encoding

    def isatty(self):
        return self._tty


class TestPipe(TestCase):
    def test_marks_sit_under_the_active_stages(self):
        lines = banner.pipe(active=("Download", "Clean"), stream=Console()).splitlines()
        labels, marks = lines[1], lines[3]
        for stage in banner.STAGES:
            start = labels.index(stage)
            under = marks[start:start + len(stage)] if start < len(marks) else ""
            expected = "^" * len(stage) if stage in ("Download", "Clean") else ""
            self.assertEqual(under.strip(), expected, stage)

    def test_no_marks_without_an_active_stage(self):
        self.assertEqual(len(banner.pipe(stream=Console()).splitlines()), 3)

    def test_falls_back_to_ascii_when_the_console_cannot_print_box_drawing(self):
        text = banner.pipe(stream=Console(encoding="cp1252"))
        text.encode("ascii")
        self.assertIn("| Download | Clean | Validate | Delete |", text)

    def test_plain_text_when_not_a_terminal(self):
        self.assertNotIn("\033[", banner.pipe(active=("Validate",), stream=Console()))
        self.assertIn("\033[", banner.pipe(active=("Validate",), stream=Console(tty=True)))


class TestStatus(TestCase):
    def test_years_are_ready_only_with_every_monthly_shard(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_dir = Path(tmpdir)
            for table in ("TimeAndWeather", "Performance", "PassUp"):
                for year, month in MONTHS:
                    (db_dir / f"{table}-{year}-{month:02d}.csv").write_text("x\n")
            (db_dir / "PassUp-2024-09.csv").write_text("x\n")
            (db_dir / "Neighborhood.csv").write_text("x\n")
            self.assertEqual(banner.academic_years_in_db(db_dir), ([2023], [2024]))

    def test_status_line_counts_everything_outside_db_as_unused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir)
            (data_dir / "db").mkdir()
            (data_dir / "db" / "Neighborhood.csv").write_bytes(b"x" * 10)
            (data_dir / "raw").mkdir()
            (data_dir / "raw" / "a.zip").write_bytes(b"x" * 2048)
            line = banner.status_line(Console(encoding="cp1252"), data_dir, data_dir / "db")
        self.assertEqual(line, " Ready: none yet | data/db 10 bytes | unused 2.0 KB")
