"""Tests for the routes downloader without requiring network access."""

import importlib.util
import tempfile
from pathlib import Path
from unittest import TestCase

_downloader_file = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "downloader"
    / "route-download.py"
)
_spec = importlib.util.spec_from_file_location("route_download", _downloader_file)
route_download = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(route_download)


class TestRoutesDownloader(TestCase):
    def test_default_csv_directory_is_routes_staging(self):
        self.assertEqual(
            route_download.convert_routes_to_csv.__defaults__[0],
            route_download.ROUTES_DIRS["staging"],
        )

    def test_moves_routes_from_static_staging_and_converts_them(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            static_dir = root / "staging" / "static"
            staging_dir = root / "staging" / "routes"
            static_dir.mkdir(parents=True)
            (static_dir / "nested").mkdir()
            source_routes = static_dir / "nested" / "routes.txt"
            source_routes.write_text(
                "route_id,agency_id,route_short_name,route_long_name,route_url,"
                "route_type,route_color,route_text_color,route_sort_order,"
                "custom_field\n"
                "R1,A1,11,Main & First,https://example.com/route/R1,3,"
                "FF0000,FFFFFF,1,custom value\n",
                encoding="utf-8",
            )

            routes_path, move_status = route_download.move_routes_to_staging(
                static_dir, staging_dir
            )
            csv_path, convert_status = route_download.convert_routes_to_csv(
                routes_path, staging_dir
            )

            self.assertEqual(routes_path, staging_dir / "routes.txt")
            self.assertTrue(routes_path.exists())
            self.assertFalse(source_routes.exists())
            self.assertEqual(csv_path, staging_dir / "Routes.csv")
            self.assertEqual(
                csv_path.read_text(encoding="utf-8"),
                "Route ID,Agency ID,Route Short Name,Route Long Name,Route Type,"
                "Route Color,Route Text Color,Route Sort Order,Custom Field\n"
                "R1,A1,11,Main & First,3,FF0000,FFFFFF,1,custom value\n",
            )
            self.assertEqual(move_status, "moved")
            self.assertEqual(convert_status, "converted")

    def test_existing_staged_routes_are_kept_when_static_source_is_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            static_dir = root / "static"
            staging_dir = root / "routes"
            staging_dir.mkdir()
            existing_routes = staging_dir / "routes.txt"
            existing_routes.write_text("existing routes", encoding="utf-8")

            path, status = route_download.move_routes_to_staging(
                static_dir, staging_dir
            )

        self.assertEqual(path, existing_routes)
        self.assertEqual(status, "skipped")

    def test_move_replaces_stale_staged_routes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            static_dir = root / "static"
            static_dir.mkdir()
            source_routes = static_dir / "routes.txt"
            source_routes.write_text("archived routes", encoding="utf-8")
            staging_dir = root / "staging" / "routes"
            staging_dir.mkdir(parents=True)
            staged_routes = staging_dir / "routes.txt"
            staged_routes.write_text("old staged routes", encoding="utf-8")

            routes_path, status = route_download.move_routes_to_staging(
                static_dir, staging_dir
            )

            self.assertEqual(
                routes_path.read_text(encoding="utf-8"), "archived routes"
            )
            self.assertEqual(status, "moved")

    def test_conversion_rejects_a_file_without_a_header(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            routes_path = root / "routes.txt"
            routes_path.write_text("", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "No header row"):
                route_download.convert_routes_to_csv(routes_path, root / "processed")


if __name__ == "__main__":
    import unittest

    unittest.main()