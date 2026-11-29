"""Tests for the archived static data downloader without network access."""

import importlib.util
import tempfile
import zipfile
from pathlib import Path
from unittest import TestCase, mock

_downloader_file = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "downloader"
    / "download-static-data.py"
)
_spec = importlib.util.spec_from_file_location(
    "download_static_data", _downloader_file
)
download_static_data = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(download_static_data)


class TestStaticDataDownloader(TestCase):
    def test_download_url_uses_archived_gtfs_feed(self):
        self.assertEqual(
            download_static_data.DOWNLOAD_URL,
            "https://wtlivewpg.com/Pages/gtfs/2024-12-15.zip",
        )

    def test_downloads_archive_and_extracts_every_member(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_dir = root / "raw" / "static"
            staging_dir = root / "staging" / "static"

            def save_zip(url, destination):
                with zipfile.ZipFile(destination, "w") as archive:
                    archive.writestr("stops.txt", "stop data")
                    archive.writestr("routes.txt", "route data")
                    archive.writestr("agency/info.txt", "agency data")

            with mock.patch.object(
                download_static_data.urllib.request,
                "urlretrieve",
                side_effect=save_zip,
            ) as retrieve:
                zip_path, download_status = download_static_data.download_zip(raw_dir)
                extracted_paths, extract_status = (
                    download_static_data.extract_static_data(zip_path, staging_dir)
                )

            self.assertEqual(zip_path, raw_dir / "2024-12-15.zip")
            self.assertEqual(download_status, "downloaded")
            self.assertEqual(extract_status, "extracted")
            self.assertEqual(
                {path.relative_to(staging_dir).as_posix() for path in extracted_paths},
                {"stops.txt", "routes.txt", "agency/info.txt"},
            )
            self.assertEqual((staging_dir / "stops.txt").read_text(), "stop data")
            self.assertEqual((staging_dir / "routes.txt").read_text(), "route data")
            self.assertEqual(
                (staging_dir / "agency" / "info.txt").read_text(), "agency data"
            )

        retrieve.assert_called_once_with(
            download_static_data.DOWNLOAD_URL, str(zip_path)
        )

    def test_existing_archive_skips_download(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            existing_zip = raw_dir / "2024-12-15.zip"
            existing_zip.touch()

            with mock.patch.object(
                download_static_data.urllib.request, "urlretrieve"
            ) as retrieve:
                path, status = download_static_data.download_zip(raw_dir)

        self.assertEqual(path, existing_zip)
        self.assertEqual(status, "skipped")
        retrieve.assert_not_called()

    def test_extract_rejects_archive_paths_outside_staging(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            zip_path = root / "archive.zip"
            staging_dir = root / "staging"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("../outside.txt", "unsafe data")

            with self.assertRaises(ValueError):
                download_static_data.extract_static_data(zip_path, staging_dir)

            self.assertFalse((root / "outside.txt").exists())


if __name__ == "__main__":
    import unittest

    unittest.main()