"""Tests for the routes downloader without requiring network access."""

import urllib.request
import io
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import load_script
from utils import paths

route_download = load_script("downloader/route-download.py")


class TestRoutesDownloader(TestCase):
    def test_default_directory_is_the_shared_gtfs_raw_directory(self):
        self.assertEqual(route_download.download_route_archives.__defaults__[0], paths.GTFS_RAW_DIR)

    def test_main_downloads_every_published_season_and_reports_the_rest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            downloaded = []

            def save_zip(url, destination):
                downloaded.append(url.rsplit("/", 1)[1])
                with zipfile.ZipFile(destination, "w") as archive:
                    archive.writestr("routes.txt", "route_id\n1\n")

            output = io.StringIO()
            with (
                mock.patch.object(route_download.download_route_archives, "__defaults__", (root,)),
                mock.patch.object(urllib.request, "urlretrieve", side_effect=save_zip),
                redirect_stdout(output),
            ):
                route_download.main(["--year", "2023"])

            self.assertCountEqual(downloaded, ["2023-06-18.zip", "2023-09-03.zip"])
            self.assertIn("No archive is published for: Next Summer.", output.getvalue())

    def test_archives_saved_by_the_stops_downloader_are_reused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            for archive in ("2023-06-18", "2023-09-03"):
                (root / f"{archive}.zip").write_bytes(b"zip")
            output = io.StringIO()
            with (
                mock.patch.object(route_download.download_route_archives, "__defaults__", (root,)),
                mock.patch.object(urllib.request, "urlretrieve") as retrieve,
                redirect_stdout(output),
            ):
                route_download.main(["--year", "2023"])
            retrieve.assert_not_called()
            self.assertEqual(
                output.getvalue(),
                "Routes Downloader Success: 2 archive(s) of academic year 2023-2024 are available. "
                "No archive is published for: Next Summer.\n",
            )

    def test_main_reports_an_unknown_year_as_failure(self):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as exit_info:
            route_download.main(["--year", "2010"])
        self.assertEqual(exit_info.exception.code, 1)
        self.assertIn("Routes Downloader Failure", output.getvalue())


if __name__ == "__main__":
    import unittest

    unittest.main()
