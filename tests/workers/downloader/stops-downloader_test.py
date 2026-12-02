"""Tests for the stops downloader without requiring network access."""

import urllib.request
import io
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import load_script
from utils import paths

stops_download = load_script("downloader/stops-download.py")


def save_zip(downloaded):
    def save(url, destination):
        downloaded.append(url.rsplit("/", 1)[1])
        with zipfile.ZipFile(destination, "w") as archive:
            archive.writestr("stops.txt", "stop_id\n1\n")
    return save


class TestStopsDownloader(TestCase):
    def test_default_directory_is_the_shared_gtfs_raw_directory(self):
        self.assertEqual(stops_download.download_stops_archives.__defaults__[0], paths.GTFS_RAW_DIR)

    def test_main_downloads_every_published_season_and_reports_the_rest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            downloaded = []
            output = io.StringIO()
            with (
                mock.patch.object(stops_download.download_stops_archives, "__defaults__", (root,)),
                mock.patch.object(urllib.request, "urlretrieve", side_effect=save_zip(downloaded)),
                redirect_stdout(output),
            ):
                stops_download.main(["--year", "2023"])

            self.assertCountEqual(downloaded, ["2023-06-18.zip", "2023-09-03.zip"])
            self.assertEqual(sorted(p.name for p in root.iterdir()), sorted(downloaded))
            self.assertIn("No archive is published for: Next Summer.", output.getvalue())
            # The downloader only downloads: nothing is extracted or converted.
            self.assertNotIn("Stops-2023.csv", output.getvalue())

    def test_main_requires_a_year(self):
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            stops_download.main([])

    def test_main_reports_an_unknown_year_as_failure(self):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as exit_info:
            stops_download.main(["--year", "2010"])
        self.assertEqual(exit_info.exception.code, 1)
        self.assertIn("Stops Downloader Failure", output.getvalue())


if __name__ == "__main__":
    import unittest

    unittest.main()
