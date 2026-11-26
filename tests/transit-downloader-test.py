"""Tests for the transit downloader module.

Tests argument parsing, URL construction, and error handling paths
without requiring network access.
"""

import io
import sys
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
from unittest import TestCase

# Add the downloader directory to the path so we can import the script
_downloader_dir = Path(__file__).resolve().parent.parent / "src" / "transit-weather-data-pipeline" / "downloader"
sys.path.insert(0, str(_downloader_dir))

# Use importlib to import the hyphenated module
import importlib.util
_spec = importlib.util.spec_from_file_location(
    "monthly_transit_download",
    _downloader_dir / "monthly-transit-download.py",
)
transit_download = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(transit_download)

_academic_year_spec = importlib.util.spec_from_file_location(
    "academic_year_transit_download",
    _downloader_dir / "academic-year-transit-download.py",
)
academic_year_download = importlib.util.module_from_spec(_academic_year_spec)
_academic_year_spec.loader.exec_module(academic_year_download)


class TestAcademicYearParseArgs(TestCase):
    def test_named_year_is_accepted(self):
        config = academic_year_download.parse_args(["--year", "2023"])

        self.assertEqual(config.year, 2023)

    def test_missing_year_is_rejected(self):
        with self.assertRaises(SystemExit):
            academic_year_download.parse_args([])

    def test_positional_year_is_rejected(self):
        with self.assertRaises(SystemExit):
            academic_year_download.parse_args(["2023"])


class TestAcademicYearWrapper(TestCase):
    def test_main_passes_named_year_and_month_options_to_child(self):
        with mock.patch.object(
            academic_year_download.subprocess,
            "run",
            return_value=mock.Mock(returncode=0),
        ) as run:
            academic_year_download.main(["--year", "2023"])

        expected_commands = [
            [
                sys.executable,
                str(_downloader_dir / "monthly-transit-download.py"),
                "--year",
                str(year),
                "--month",
                str(month),
            ]
            for year, month in academic_year_download.get_academic_year_months(2023)
        ]
        self.assertEqual([call.args[0] for call in run.call_args_list], expected_commands)


class TestParseArgs(TestCase):
    """Test the argument parsing function."""

    def test_year_and_month_as_number(self):
        config = transit_download.parse_args(["--year", "2023", "--month", "7"])
        self.assertEqual(config.year, 2023)
        self.assertEqual(config.month_num, 7)

    def test_month_as_abbreviation(self):
        config = transit_download.parse_args(["--year", "2023", "--month", "Jul"])
        self.assertEqual(config.month_num, 7)

    def test_month_as_full_name(self):
        config = transit_download.parse_args(["--year", "2023", "--month", "July"])
        self.assertEqual(config.month_num, 7)

    def test_month_case_insensitive(self):
        config = transit_download.parse_args(["--year", "2023", "--month", "january"])
        self.assertEqual(config.month_num, 1)

    def test_invalid_month_name(self):
        with self.assertRaises(SystemExit):
            transit_download.parse_args(["--year", "2023", "--month", "Foo"])

    def test_month_out_of_range(self):
        with self.assertRaises(SystemExit):
            transit_download.parse_args(["--year", "2023", "--month", "13"])

    def test_missing_year(self):
        with self.assertRaises(SystemExit):
            transit_download.parse_args(["--month", "7"])

    def test_missing_month(self):
        with self.assertRaises(SystemExit):
            transit_download.parse_args(["--year", "2023"])


class TestGetDownloadUrl(TestCase):
    """Test URL construction."""

    def test_url_format(self):
        url = transit_download.get_download_url(2023, 7)
        self.assertEqual(
            url,
            "https://wpgopendata.blob.core.windows.net"
            "/transit-on-time-archive/on_time_performance_2023_07.zip",
        )

    def test_url_with_leading_zero_month(self):
        url = transit_download.get_download_url(2023, 1)
        self.assertIn("on_time_performance_2023_01.zip", url)


class TestDownloadZip(TestCase):
    """Test ZIP download with mocked network calls."""

    def test_404_error(self):
        """A 404 response should exit with a clear message."""
        output = io.StringIO()
        with mock.patch.object(
            transit_download.urllib.request,
            "urlretrieve",
            side_effect=transit_download.urllib.error.HTTPError(
                "", 404, "Not Found", {}, None
            ),
        ):
            with redirect_stdout(output), self.assertRaises(SystemExit) as cm:
                transit_download.download_zip(
                    "http://example.com/file.zip", "/tmp/out.zip"
                )
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("not found", output.getvalue().lower())

    def test_network_error(self):
        """A network error should exit with a clear message."""
        output = io.StringIO()
        with mock.patch.object(
            transit_download.urllib.request,
            "urlretrieve",
            side_effect=transit_download.urllib.error.URLError("Connection refused"),
        ):
            with redirect_stdout(output), self.assertRaises(SystemExit) as cm:
                transit_download.download_zip("http://example.com/file.zip", "/tmp/out.zip")
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("network failure", output.getvalue().lower())


class TestExtractCsv(TestCase):
    """Test CSV extraction from ZIP files."""

    def test_extract_csv_from_zip(self):
        """A valid ZIP with a CSV should extract correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            zip_path = tmpdir / "on_time_performance_2023_07.zip"
            staging_dir = tmpdir / "staging"

            # Create a test ZIP with a CSV inside
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("data.csv", "col1,col2\n1,2\n")

            csv_path, status = transit_download.extract_csv(zip_path, staging_dir)
            self.assertEqual(status, "extracted")
            self.assertTrue(csv_path.exists())
            self.assertEqual(csv_path.name, "on_time_performance_2023_07.csv")
            self.assertEqual(csv_path.read_text(), "col1,col2\n1,2\n")

    def test_no_csv_in_zip(self):
        """A ZIP without a CSV should exit with an error."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            zip_path = tmpdir / "on_time_performance_2023_07.zip"
            staging_dir = tmpdir / "staging"

            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("data.txt", "not a csv\n")

            output = io.StringIO()
            with redirect_stdout(output), self.assertRaises(SystemExit) as cm:
                transit_download.extract_csv(zip_path, staging_dir)
            self.assertEqual(cm.exception.code, 1)
            self.assertIn("no csv file found", output.getvalue().lower())

    def test_bad_zip_file(self):
        """An invalid ZIP file should exit with an error."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            zip_path = tmpdir / "on_time_performance_2023_07.zip"
            staging_dir = tmpdir / "staging"

            # Write garbage data
            zip_path.write_bytes(b"not a zip file")

            output = io.StringIO()
            with redirect_stdout(output), self.assertRaises(SystemExit) as cm:
                transit_download.extract_csv(zip_path, staging_dir)
            self.assertEqual(cm.exception.code, 1)
            self.assertIn("not a valid zip file", output.getvalue().lower())


if __name__ == "__main__":
    import unittest
    unittest.main()
