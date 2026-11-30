"""Tests for the stops downloader without requiring network access."""

import importlib.util
import io
import tempfile
import urllib.error
import zipfile
from contextlib import redirect_stdout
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

STOPS_TXT = (
    "stop_id,stop_code,stop_name,stop_url,stop_lat,stop_lon,"
    "location_type,parent_station,wheelchair_boarding,platform_code,"
    "custom_field\n"
    "100,100,Main & First,https://example.com/stop/100,49.9,-97.1,"
    "0,,1,A,custom value\n"
)


def make_zip(path, members):
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in members.items():
            archive.writestr(name, text)


def read(path):
    return Path(path).read_text(encoding="utf-8")


class TestArchives(TestCase):
    def test_each_year_has_previous_summer_fall_and_next_summer(self):
        self.assertEqual(
            stops_download.archives_for(2022),
            [("Previous Summer", "2022-06-19"), ("Fall", "2022-09-04"), ("Next Summer", "2023-06-18")],
        )

    def test_unpublished_seasons_are_none(self):
        self.assertEqual(
            stops_download.archives_for(2023),
            [("Previous Summer", "2023-06-18"), ("Fall", "2023-09-03"), ("Next Summer", None)],
        )

    def test_every_year_has_its_fall_archive(self):
        for year, (previous, fall, following) in stops_download.GTFS_STOP_ARCHIVES.items():
            with self.subTest(year=year):
                self.assertTrue(fall.startswith(f"{year}-09-"))
                for archive in (previous, following):
                    if archive is not None:
                        self.assertRegex(archive, r"^\d{4}-(0[5-8])-\d{2}$")

    def test_unknown_year_is_an_error(self):
        with self.assertRaises(ValueError):
            stops_download.archives_for(2010)

    def test_download_url(self):
        self.assertEqual(
            stops_download.download_url("2023-09-03"),
            "https://wtlivewpg.com/Pages/gtfs/2023-09-03.zip",
        )


class TestDownloadAndExtract(TestCase):
    def test_downloads_and_extracts_an_archive(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            def save_zip(url, destination):
                self.assertTrue(url.endswith("/2023-09-03.zip"))
                make_zip(destination, {"stops.txt": STOPS_TXT, "routes.txt": "x"})

            with mock.patch.object(stops_download.urllib.request, "urlretrieve", side_effect=save_zip):
                zip_path, status = stops_download.download_archive("2023-09-03", root / "raw")
            stops_path, extract_status = stops_download.extract_stops(zip_path, root / "staging")

            self.assertEqual((zip_path, status), (root / "raw" / "2023-09-03.zip", "downloaded"))
            self.assertEqual((stops_path.name, extract_status), ("stops-2023-09-03.txt", "extracted"))
            self.assertEqual(read(stops_path), STOPS_TXT)

    def test_existing_archive_is_not_downloaded_again(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            (raw_dir / "2023-09-03.zip").write_bytes(b"zip")
            with mock.patch.object(stops_download.urllib.request, "urlretrieve") as retrieve:
                path, status = stops_download.download_archive("2023-09-03", raw_dir)
            retrieve.assert_not_called()
            self.assertEqual((path.name, status), ("2023-09-03.zip", "skipped"))

    def test_failed_download_leaves_no_archive(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)

            def fail(url, destination):
                Path(destination).write_bytes(b"half")
                raise urllib.error.URLError("offline")

            with mock.patch.object(stops_download.urllib.request, "urlretrieve", side_effect=fail):
                with self.assertRaises(RuntimeError):
                    stops_download.download_archive("2023-09-03", raw_dir)
            self.assertEqual(list(raw_dir.iterdir()), [])

    def test_archive_without_stops_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = Path(tmpdir) / "2023-09-03.zip"
            make_zip(zip_path, {"routes.txt": "x"})
            with self.assertRaises(FileNotFoundError):
                stops_download.extract_stops(zip_path, Path(tmpdir) / "staging")


class TestUnion(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def stops_file(self, name, text):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_single_archive_is_converted_with_readable_columns(self):
        source = self.stops_file("a.txt", STOPS_TXT)
        path, count = stops_download.union_stops_to_csv([("2023-09-03", source)], 2023, self.root / "out")
        self.assertEqual((path.name, count), ("Stops-2023.csv", 1))
        self.assertEqual(
            read(path),
            "Stop Number,Stop Name,Latitude,Longitude,Location Type,Parent Station,"
            "Wheelchair Boarding,Platform Code,Custom Field,Source Archive\n"
            "100,Main & First,49.9,-97.1,0,,1,A,custom value,2023-09-03\n",
        )

    def test_union_has_one_row_per_stop_and_the_newest_archive_wins(self):
        summer = self.stops_file("s.txt", "stop_id,stop_name,stop_lat,stop_lon\n1,Old name,49.1,-97.1\n2,Retired,49.2,-97.2\n")
        fall = self.stops_file("f.txt", "stop_id,stop_name,stop_lat,stop_lon\n1,New name,49.11,-97.11\n3,Opened,49.3,-97.3\n")
        # Given newest first, the union still orders archives by date.
        path, count = stops_download.union_stops_to_csv(
            [("2023-09-03", fall), ("2023-06-18", summer)], 2023, self.root / "out"
        )
        self.assertEqual(count, 3)
        self.assertEqual(
            read(path),
            "Stop Number,Stop Name,Latitude,Longitude,Source Archive\n"
            "1,New name,49.11,-97.11,2023-09-03\n"
            "2,Retired,49.2,-97.2,2023-06-18\n"
            "3,Opened,49.3,-97.3,2023-09-03\n",
        )

    def test_columns_missing_from_one_archive_are_left_empty(self):
        a = self.stops_file("a.txt", "stop_id,stop_name,tts_stop_name\n1,A,Ay\n")
        b = self.stops_file("b.txt", "stop_id,stop_name\n2,B\n")
        path, _ = stops_download.union_stops_to_csv([("2023-06-18", a), ("2023-09-03", b)], 2023, self.root / "out")
        self.assertEqual(
            read(path),
            "Stop Number,Stop Name,Text-to-Speech Stop Name,Source Archive\n"
            "1,A,Ay,2023-06-18\n"
            "2,B,,2023-09-03\n",
        )

    def test_source_without_stop_id_is_an_error(self):
        bad = self.stops_file("bad.txt", "stop_name\nA\n")
        with self.assertRaises(ValueError):
            stops_download.union_stops_to_csv([("2023-09-03", bad)], 2023, self.root / "out")


class TestMain(TestCase):
    def test_main_downloads_every_published_season_and_reports_the_rest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            downloaded = []

            def save_zip(url, destination):
                downloaded.append(url.rsplit("/", 1)[1])
                make_zip(destination, {"stops.txt": STOPS_TXT})

            output = io.StringIO()
            with (
                mock.patch.dict(stops_download.STOPS_DIRS, {"raw": root / "raw", "staging": root / "staging"}),
                mock.patch.object(stops_download.download_archive, "__defaults__", (root / "raw",)),
                mock.patch.object(stops_download.extract_stops, "__defaults__", (root / "staging",)),
                mock.patch.object(stops_download.union_stops_to_csv, "__defaults__", (root / "staging",)),
                mock.patch.object(stops_download.urllib.request, "urlretrieve", side_effect=save_zip),
                redirect_stdout(output),
            ):
                stops_download.main(["--year", "2023"])

            self.assertEqual(downloaded, ["2023-06-18.zip", "2023-09-03.zip"])
            self.assertTrue((root / "staging" / "Stops-2023.csv").is_file())
            self.assertIn("No archive is published for: Next Summer.", output.getvalue())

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
