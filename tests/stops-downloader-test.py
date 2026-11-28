"""Tests for the stops downloader without requiring network access."""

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
    / "stops-download.py"
)
_spec = importlib.util.spec_from_file_location("stops_download", _downloader_file)
stops_download = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stops_download)


class TestStopsDownloader(TestCase):
    def test_downloads_extracts_and_converts_stops(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_dir = root / "raw" / "stops"
            staging_dir = root / "staging" / "stops"
            processed_dir = root / "processed" / "stops"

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

            with mock.patch.object(
                stops_download.urllib.request,
                "urlretrieve",
                side_effect=save_zip,
            ) as retrieve:
                zip_path, download_status = stops_download.download_zip(raw_dir)
                stops_path, extract_status = stops_download.extract_stops(
                    zip_path, staging_dir
                )
                csv_path, convert_status = stops_download.convert_stops_to_csv(
                    stops_path, processed_dir
                )

            self.assertEqual(zip_path, raw_dir / "google_transit.zip")
            self.assertEqual(stops_path, staging_dir / "stops.txt")
            self.assertTrue(stops_path.exists())
            self.assertEqual(csv_path, processed_dir / "Stops.csv")
            self.assertEqual(
                csv_path.read_text(encoding="utf-8"),
                "Stop Number,Stop Name,Latitude,Longitude,Location Type,Parent Station,"
                "Wheelchair Boarding,Platform Code,Custom Field\n"
                "100,Main & First,49.9,-97.1,0,,1,A,custom value\n",
            )
            self.assertEqual(download_status, "downloaded")
            self.assertEqual(extract_status, "extracted")
            self.assertEqual(convert_status, "converted")

        retrieve.assert_called_once_with(stops_download.DOWNLOAD_URL, str(zip_path))

    def test_download_url_is_winnipeg_transit_gtfs_feed(self):
        self.assertEqual(
            stops_download.DOWNLOAD_URL,
            "https://gtfs.winnipegtransit.com/google_transit.zip",
        )

    def test_existing_zip_skips_download(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            existing_zip = raw_dir / "google_transit.zip"
            existing_zip.touch()

            with mock.patch.object(
                stops_download.urllib.request, "urlretrieve"
            ) as retrieve:
                path, status = stops_download.download_zip(raw_dir)

        self.assertEqual(path, existing_zip)
        self.assertEqual(status, "skipped")
        retrieve.assert_not_called()


if __name__ == "__main__":
    import unittest

    unittest.main()