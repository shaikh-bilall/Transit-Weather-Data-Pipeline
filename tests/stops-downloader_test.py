"""Tests for the stops downloader without requiring network access."""

import importlib.util
import inspect
import tempfile
import zipfile
from pathlib import Path
from unittest import TestCase, mock

_downloader_file = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "downloader"
    / "stops-download.py"
)
_spec = importlib.util.spec_from_file_location("stops_download", _downloader_file)
stops_download = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stops_download)


class TestStopsDownloader(TestCase):
    def test_default_conversion_destination_is_staging(self):
        destination = inspect.signature(
            stops_download.convert_stops_to_csv
        ).parameters["staging_dir"].default

        self.assertEqual(destination, stops_download.STOPS_DIRS["staging"])

    def test_download_url_is_the_last_archive_before_the_2025_overhaul(self):
        self.assertEqual(
            stops_download.DOWNLOAD_URL,
            "https://wtlivewpg.com/Pages/gtfs/2025-04-13.zip",
        )

    def test_downloads_extracts_and_converts_stops(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_dir = root / "raw" / "stops"
            staging_dir = root / "staging" / "stops"

            def save_zip(url, destination):
                with zipfile.ZipFile(destination, "w") as archive:
                    archive.writestr(
                        "stops.txt",
                        "stop_id,stop_code,stop_name,stop_url,stop_lat,stop_lon,"
                        "location_type,parent_station,wheelchair_boarding,platform_code,"
                        "custom_field\n"
                        "100,100,Main & First,https://example.com/stop/100,49.9,-97.1,"
                        "0,,1,A,custom value\n",
                    )
                    archive.writestr("routes.txt", "route data")

            with mock.patch.object(
                stops_download.urllib.request, "urlretrieve", side_effect=save_zip
            ):
                zip_path, download_status = stops_download.download_archive(raw_dir)
            stops_path, extract_status = stops_download.extract_stops(zip_path, staging_dir)
            csv_path, convert_status = stops_download.convert_stops_to_csv(
                stops_path, staging_dir
            )

            self.assertEqual(zip_path, raw_dir / "2025-04-13.zip")
            self.assertEqual(download_status, "downloaded")
            self.assertEqual(stops_path, staging_dir / "stops.txt")
            self.assertEqual(extract_status, "extracted")
            self.assertEqual(csv_path, staging_dir / "Stops.csv")
            self.assertEqual(
                csv_path.read_text(encoding="utf-8"),
                "Stop Number,Stop Name,Latitude,Longitude,Location Type,Parent Station,"
                "Wheelchair Boarding,Platform Code,Custom Field\n"
                "100,Main & First,49.9,-97.1,0,,1,A,custom value\n",
            )
            self.assertEqual(convert_status, "converted")
            self.assertEqual(sorted(p.name for p in staging_dir.iterdir()), ["Stops.csv", "stops.txt"])

    def test_existing_archive_is_not_downloaded_again(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            (raw_dir / "2025-04-13.zip").write_bytes(b"zip")
            with mock.patch.object(stops_download.urllib.request, "urlretrieve") as retrieve:
                path, status = stops_download.download_archive(raw_dir)
            retrieve.assert_not_called()
            self.assertEqual((path.name, status), ("2025-04-13.zip", "skipped"))

    def test_failed_download_leaves_no_archive(self):
        import urllib.error

        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)

            def fail(url, destination):
                Path(destination).write_bytes(b"half")
                raise urllib.error.URLError("offline")

            with mock.patch.object(stops_download.urllib.request, "urlretrieve", side_effect=fail):
                with self.assertRaises(RuntimeError):
                    stops_download.download_archive(raw_dir)
            self.assertEqual(list(raw_dir.iterdir()), [])

    def test_extract_replaces_stale_staged_stops(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            zip_path = root / "a.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("nested/stops.txt", "archived 2025 stops")
            staging_dir = root / "staging"
            staging_dir.mkdir()
            (staging_dir / "stops.txt").write_text("old stops", encoding="utf-8")

            path, _ = stops_download.extract_stops(zip_path, staging_dir)
            self.assertEqual(path.read_text(encoding="utf-8"), "archived 2025 stops")

    def test_archive_without_stops_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = Path(tmpdir) / "a.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("routes.txt", "x")
            with self.assertRaises(FileNotFoundError):
                stops_download.extract_stops(zip_path, Path(tmpdir) / "staging")


if __name__ == "__main__":
    import unittest

    unittest.main()