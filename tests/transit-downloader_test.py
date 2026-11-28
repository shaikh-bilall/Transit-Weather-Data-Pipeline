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
        """A 404 response should raise a clear error for the CLI to report."""
        with mock.patch.object(
            transit_download.urllib.request,
            "urlretrieve",
            side_effect=transit_download.urllib.error.HTTPError(
                "", 404, "Not Found", {}, None
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "Dataset not found"):
                transit_download.download_zip(
                    "http://example.com/file.zip", "/tmp/out.zip"
                )

    def test_network_error(self):
        """A network error should raise a clear error for the CLI to report."""
        with mock.patch.object(
            transit_download.urllib.request,
            "urlretrieve",
            side_effect=transit_download.urllib.error.URLError("Connection refused"),
        ):
            with self.assertRaisesRegex(RuntimeError, "Network failure"):
                transit_download.download_zip("http://example.com/file.zip", "/tmp/out.zip")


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
        """A ZIP without a CSV should raise an error for the CLI to report."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            zip_path = tmpdir / "on_time_performance_2023_07.zip"
            staging_dir = tmpdir / "staging"

            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("data.txt", "not a csv\n")

            with self.assertRaisesRegex(ValueError, "No CSV file found"):
                transit_download.extract_csv(zip_path, staging_dir)

    def test_bad_zip_file(self):
        """An invalid ZIP file should raise an error for the CLI to report."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            zip_path = tmpdir / "on_time_performance_2023_07.zip"
            staging_dir = tmpdir / "staging"

            # Write garbage data
            zip_path.write_bytes(b"not a zip file")

            with self.assertRaisesRegex(ValueError, "not a valid ZIP file"):
                transit_download.extract_csv(zip_path, staging_dir)


class TestMain(TestCase):
    """Test download and extraction decisions for existing files."""

    def test_main_reports_success_for_downloaded_zip_and_extracted_csv(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_dir = root / "raw"
            staging_dir = root / "staging"
            output = io.StringIO()

            def save_zip(_url, filename):
                self._write_zip(Path(filename))

            with (
                mock.patch.object(
                    transit_download,
                    "TRANSIT_DIRS",
                    {"raw": raw_dir, "staging": staging_dir},
                ),
                mock.patch.object(
                    transit_download.urllib.request,
                    "urlretrieve",
                    side_effect=save_zip,
                ),
                redirect_stdout(output),
            ):
                transit_download.main(["--year", "2023", "--month", "7"])

        self.assertEqual(
            output.getvalue(),
            "Transit Downloader Success: "
            "on_time_performance_2023_07.zip was downloaded successfully.\n"
            "Transit Downloader Success: "
            "on_time_performance_2023_07.csv was extracted successfully.\n",
        )

    def test_main_reports_download_failure_on_one_line(self):
        output = io.StringIO()
        error = transit_download.urllib.error.HTTPError(
            "", 404, "Not Found", {}, None
        )
        with (
            mock.patch.object(
                transit_download.urllib.request,
                "urlretrieve",
                side_effect=error,
            ),
            redirect_stdout(output),
            self.assertRaises(SystemExit),
        ):
            transit_download.main(["--year", "2023", "--month", "7"])

        self.assertEqual(len(output.getvalue().splitlines()), 1)
        self.assertTrue(output.getvalue().startswith("Transit Downloader Failure: "))

    def _run_main(self, root):
        raw_dir = root / "raw"
        staging_dir = root / "staging"
        zip_path = raw_dir / "on_time_performance_2023_07.zip"
        csv_path = staging_dir / "on_time_performance_2023_07.csv"
        with mock.patch.object(
            transit_download,
            "TRANSIT_DIRS",
            {"raw": raw_dir, "staging": staging_dir},
        ), redirect_stdout(io.StringIO()):
            result = transit_download.main(["--year", "2023", "--month", "7"])
        return result, zip_path, csv_path

    def _write_zip(self, zip_path):
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("data.csv", "col1,col2\n1,2\n")

    def test_downloads_and_extracts_when_zip_and_csv_are_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            def save_zip(_url, filename):
                self._write_zip(Path(filename))

            with mock.patch.object(
                transit_download.urllib.request, "urlretrieve", side_effect=save_zip
            ) as retrieve:
                result, zip_path, csv_path = self._run_main(root)

            retrieve.assert_called_once()
            self.assertTrue(zip_path.exists())
            self.assertEqual(result, csv_path)
            self.assertEqual(csv_path.read_text(), "col1,col2\n1,2\n")

    def test_extracts_existing_zip_without_downloading(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            zip_path = root / "raw" / "on_time_performance_2023_07.zip"
            self._write_zip(zip_path)

            with mock.patch.object(
                transit_download.urllib.request, "urlretrieve"
            ) as retrieve:
                result, _, csv_path = self._run_main(root)

            retrieve.assert_not_called()
            self.assertEqual(result, csv_path)
            self.assertEqual(csv_path.read_text(), "col1,col2\n1,2\n")

    def test_skips_download_and_extraction_when_csv_exists_without_zip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            csv_path = root / "staging" / "on_time_performance_2023_07.csv"
            csv_path.parent.mkdir(parents=True)
            csv_path.write_text("existing csv\n")

            with mock.patch.object(
                transit_download.urllib.request, "urlretrieve"
            ) as retrieve, mock.patch.object(
                transit_download, "extract_csv", wraps=transit_download.extract_csv
            ) as extract:
                result, zip_path, actual_csv_path = self._run_main(root)

            retrieve.assert_not_called()
            extract.assert_not_called()
            self.assertFalse(zip_path.exists())
            self.assertEqual(result, actual_csv_path)
            self.assertEqual(csv_path.read_text(), "existing csv\n")

    def test_skips_download_and_extraction_when_zip_and_csv_exist(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            zip_path = root / "raw" / "on_time_performance_2023_07.zip"
            csv_path = root / "staging" / "on_time_performance_2023_07.csv"
            self._write_zip(zip_path)
            csv_path.parent.mkdir(parents=True)
            csv_path.write_text("existing csv\n")

            with mock.patch.object(
                transit_download.urllib.request, "urlretrieve"
            ) as retrieve, mock.patch.object(
                transit_download, "extract_csv", wraps=transit_download.extract_csv
            ) as extract:
                result, _, actual_csv_path = self._run_main(root)

            retrieve.assert_not_called()
            extract.assert_not_called()
            self.assertEqual(result, actual_csv_path)
            self.assertEqual(csv_path.read_text(), "existing csv\n")


if __name__ == "__main__":
    import unittest
    unittest.main()
