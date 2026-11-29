"""Tests for the stops downloader without requiring network access."""

import importlib.util
import inspect
import tempfile
from pathlib import Path
from unittest import TestCase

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

    def test_moves_stops_from_static_staging_and_converts_them(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            static_dir = root / "staging" / "static"
            staging_dir = root / "staging" / "stops"
            processed_dir = root / "processed" / "stops"
            static_dir.mkdir(parents=True)
            (static_dir / "nested").mkdir()
            source_stops = static_dir / "nested" / "stops.txt"
            source_stops.write_text(
                "stop_id,stop_code,stop_name,stop_url,stop_lat,stop_lon,"
                "location_type,parent_station,wheelchair_boarding,platform_code,"
                "custom_field\n"
                "100,100,Main & First,https://example.com/stop/100,49.9,-97.1,"
                "0,,1,A,custom value\n",
                encoding="utf-8",
            )

            stops_path, move_status = stops_download.move_stops_to_staging(
                static_dir, staging_dir
            )
            csv_path, convert_status = stops_download.convert_stops_to_csv(
                stops_path, staging_dir
            )

            self.assertEqual(stops_path, staging_dir / "stops.txt")
            self.assertTrue(stops_path.exists())
            self.assertFalse(source_stops.exists())
            self.assertEqual(csv_path, staging_dir / "Stops.csv")
            self.assertFalse(processed_dir.exists())
            self.assertEqual(
                csv_path.read_text(encoding="utf-8"),
                "Stop Number,Stop Name,Latitude,Longitude,Location Type,Parent Station,"
                "Wheelchair Boarding,Platform Code,Custom Field\n"
                "100,Main & First,49.9,-97.1,0,,1,A,custom value\n",
            )
            self.assertEqual(move_status, "moved")
            self.assertEqual(convert_status, "converted")

    def test_existing_staged_stops_are_kept_when_static_source_is_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            static_dir = root / "static"
            staging_dir = root / "stops"
            staging_dir.mkdir()
            existing_stops = staging_dir / "stops.txt"
            existing_stops.write_text("existing stops", encoding="utf-8")

            path, status = stops_download.move_stops_to_staging(
                static_dir, staging_dir
            )

        self.assertEqual(path, existing_stops)
        self.assertEqual(status, "skipped")

    def test_move_replaces_stale_staged_stops(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            static_dir = root / "static"
            static_dir.mkdir()
            source_stops = static_dir / "stops.txt"
            source_stops.write_text("archived 2024 stops", encoding="utf-8")
            staging_dir = root / "staging" / "stops"
            staging_dir.mkdir(parents=True)
            staged_stops = staging_dir / "stops.txt"
            staged_stops.write_text("old live feed stops", encoding="utf-8")

            stops_path, status = stops_download.move_stops_to_staging(
                static_dir, staging_dir
            )
            self.assertEqual(
                stops_path.read_text(encoding="utf-8"), "archived 2024 stops"
            )
            self.assertEqual(status, "moved")


if __name__ == "__main__":
    import unittest

    unittest.main()