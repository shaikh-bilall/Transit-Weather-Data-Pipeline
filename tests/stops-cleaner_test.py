"""Tests for the stops cleaner: extract each archive's stops and union them."""

import io
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from db_support import load_script

stops_cleaner = load_script("cleaner/stops-cleaner.py")

STOPS_TXT = (
    "stop_id,stop_code,stop_name,stop_url,stop_lat,stop_lon,"
    "location_type,parent_station,wheelchair_boarding,platform_code,"
    "custom_field\n"
    "100,100,Main & First,https://example.com/stop/100,49.9,-97.1,"
    "0,,1,A,custom value\n"
)


def make_zip(path, members):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in members.items():
            archive.writestr(name, text)


def read(path):
    return Path(path).read_text(encoding="utf-8")


class TestExtract(TestCase):
    def test_extracts_stops_named_by_archive(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            make_zip(root / "2023-09-03.zip", {"stops.txt": STOPS_TXT, "routes.txt": "x"})
            path = stops_cleaner.extract_stops(root / "2023-09-03.zip", root / "staging")
            self.assertEqual(path.name, "stops-2023-09-03.txt")
            self.assertEqual(read(path), STOPS_TXT)

    def test_archive_without_stops_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = Path(tmpdir) / "2023-09-03.zip"
            make_zip(zip_path, {"routes.txt": "x"})
            with self.assertRaises(FileNotFoundError):
                stops_cleaner.extract_stops(zip_path, Path(tmpdir) / "staging")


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
        path, count = stops_cleaner.union_stops_to_csv([("2023-09-03", source)], 2023, self.root / "out")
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
        path, count = stops_cleaner.union_stops_to_csv(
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
        path, _ = stops_cleaner.union_stops_to_csv([("2023-06-18", a), ("2023-09-03", b)], 2023, self.root / "out")
        self.assertEqual(
            read(path),
            "Stop Number,Stop Name,Text-to-Speech Stop Name,Source Archive\n"
            "1,A,Ay,2023-06-18\n"
            "2,B,,2023-09-03\n",
        )

    def test_source_without_stop_id_is_an_error(self):
        bad = self.stops_file("bad.txt", "stop_name\nA\n")
        with self.assertRaises(ValueError):
            stops_cleaner.union_stops_to_csv([("2023-09-03", bad)], 2023, self.root / "out")


class TestMain(TestCase):
    def test_main_cleans_every_downloaded_archive(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            make_zip(root / "raw" / "2023-06-18.zip", {"stops.txt": "stop_id,stop_name\n1,Old\n2,Gone\n"})
            make_zip(root / "raw" / "2023-09-03.zip", {"stops.txt": "stop_id,stop_name\n1,New\n"})
            output = io.StringIO()
            with (
                mock.patch.object(stops_cleaner.clean_stops, "__defaults__", (root / "raw", root / "staging")),
                redirect_stdout(output),
            ):
                stops_cleaner.main(["--year", "2023"])
            self.assertEqual(
                read(root / "staging" / "Stops-2023.csv"),
                "Stop Number,Stop Name,Source Archive\n1,New,2023-09-03\n2,Gone,2023-06-18\n",
            )
            self.assertTrue((root / "staging" / "stops-2023-06-18.txt").is_file())
            self.assertIn("Stops Cleaner Success: Stops-2023.csv (2 stops", output.getvalue())

    def test_main_fails_when_an_archive_was_not_downloaded(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            output = io.StringIO()
            with (
                mock.patch.object(stops_cleaner.clean_stops, "__defaults__", (root, root)),
                redirect_stdout(output),
                self.assertRaises(SystemExit) as exit_info,
            ):
                stops_cleaner.main(["--year", "2023"])
            self.assertEqual(exit_info.exception.code, 1)
            self.assertIn("Stops Cleaner Failure", output.getvalue())


if __name__ == "__main__":
    import unittest

    unittest.main()
