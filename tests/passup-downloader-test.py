"""Tests for the pass-up downloader without requiring network access."""

import importlib.util
import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest import TestCase, mock

_downloader_dir = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "downloader"
)
_spec = importlib.util.spec_from_file_location(
    "passup_download",
    _downloader_dir / "passup-download.py",
)
passup_download = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(passup_download)


class TestDownloadUrl(TestCase):
    def test_uses_socrata_full_export_endpoint(self):
        self.assertEqual(
            passup_download.DOWNLOAD_URL,
            "https://data.winnipeg.ca/api/v3/views/mer2-irmb/export.csv",
        )


class TestParseArgs(TestCase):
    def test_year_is_required_and_parsed(self):
        config = passup_download.parse_args(["--year", "2023"])

        self.assertEqual(config.year, 2023)
        self.assertIsNone(config.month_num)

    def test_numeric_month_is_parsed(self):
        config = passup_download.parse_args(["--year", "2023", "--month", "7"])

        self.assertEqual(config.month_num, 7)

    def test_named_month_is_parsed(self):
        config = passup_download.parse_args(["--year", "2023", "--month", "Oct"])

        self.assertEqual(config.month_num, 10)

    def test_invalid_month_is_rejected(self):
        with self.assertRaises(SystemExit):
            passup_download.parse_args(["--year", "2023", "--month", "13"])

    def test_missing_year_is_rejected(self):
        with self.assertRaises(SystemExit):
            passup_download.parse_args([])


class TestFindMatchingDownload(TestCase):
    def test_newer_snapshot_covers_requested_year(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            snapshot = raw_dir / "Transit_Pass-ups_20261127.csv"
            snapshot.touch()

            self.assertEqual(
                passup_download.find_matching_download(raw_dir, 2023),
                snapshot,
            )

    def test_older_and_invalid_snapshots_do_not_match(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            (raw_dir / "Transit_Pass-ups_20221231.csv").touch()
            (raw_dir / "Transit_Pass-ups_20261340.csv").touch()
            (raw_dir / "Transit_Pass-ups_2026.csv").touch()

            self.assertIsNone(passup_download.find_matching_download(raw_dir, 2023))

    def test_latest_qualifying_snapshot_is_returned(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            earlier = raw_dir / "Transit_Pass-ups_20240101.csv"
            later = raw_dir / "Transit_Pass-ups_20261127.csv"
            earlier.touch()
            later.touch()

            self.assertEqual(
                passup_download.find_matching_download(raw_dir, 2023), later
            )

    def test_snapshot_after_requested_month_matches(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            snapshot = raw_dir / "Transit_Pass-ups_20231015.csv"
            snapshot.touch()

            self.assertEqual(
                passup_download.find_matching_download(raw_dir, 2023, 9),
                snapshot,
            )

    def test_snapshot_before_requested_month_does_not_match(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            (raw_dir / "Transit_Pass-ups_20230630.csv").touch()

            self.assertIsNone(
                passup_download.find_matching_download(raw_dir, 2023, 7)
            )


class TestDownloadData(TestCase):
    def test_matching_snapshot_skips_download(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            snapshot = raw_dir / "Transit_Pass-ups_20260115.csv"
            snapshot.touch()

            with mock.patch.object(passup_download.urllib.request, "urlretrieve") as retrieve:
                path, status = passup_download.download_data(
                    2023, raw_dir, today=date(2026, 11, 27)
                )

        self.assertEqual(path, snapshot)
        self.assertEqual(status, "skipped")
        retrieve.assert_not_called()

    def test_snapshot_before_requested_month_triggers_download(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            (raw_dir / "Transit_Pass-ups_20230630.csv").touch()

            def save_csv(url, destination):
                Path(destination).write_text("col1,col2\n1,2\n")

            with mock.patch.object(
                passup_download.urllib.request, "urlretrieve", side_effect=save_csv
            ) as retrieve:
                path, status = passup_download.download_data(
                    2023, raw_dir, month=7, today=date(2026, 11, 27)
                )

        self.assertEqual(status, "downloaded")
        retrieve.assert_called_once_with(passup_download.DOWNLOAD_URL, str(path))

    def test_downloads_when_existing_snapshot_predates_requested_year(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            (raw_dir / "Transit_Pass-ups_20221231.csv").touch()

            def save_csv(url, destination):
                Path(destination).write_text("col1,col2\n1,2\n")

            with mock.patch.object(
                passup_download.urllib.request, "urlretrieve", side_effect=save_csv
            ) as retrieve:
                path, status = passup_download.download_data(
                    2023, raw_dir, today=date(2026, 11, 27)
                )
            contents = path.read_text()

        self.assertEqual(path.name, "Transit_Pass-ups_20261127.csv")
        self.assertEqual(status, "downloaded")
        self.assertEqual(contents, "col1,col2\n1,2\n")
        retrieve.assert_called_once_with(passup_download.DOWNLOAD_URL, str(path))


if __name__ == "__main__":
    import unittest

    unittest.main()