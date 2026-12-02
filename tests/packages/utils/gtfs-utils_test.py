"""Tests for the shared GTFS archive helpers in utils, without network access."""

import io
import tempfile
import urllib.error
import urllib.request
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

import support  # noqa: F401  (puts the package on sys.path)
from utils import gtfs_archives, gtfs_records, months, paths


def make_zip(path, members):
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in members.items():
            archive.writestr(name, text)


class TestArchives(TestCase):
    def test_each_year_has_previous_summer_fall_and_next_summer(self):
        self.assertEqual(
            gtfs_archives.gtfs_archives_for(2022),
            [("Previous Summer", "2022-06-19"), ("Fall", "2022-09-04"), ("Next Summer", "2023-06-18")],
        )

    def test_unpublished_seasons_are_none(self):
        self.assertEqual(
            gtfs_archives.gtfs_archives_for(2023),
            [("Previous Summer", "2023-06-18"), ("Fall", "2023-09-03"), ("Next Summer", None)],
        )

    def test_every_year_has_its_fall_archive(self):
        for year, (previous, fall, following) in gtfs_archives.GTFS_ARCHIVES.items():
            with self.subTest(year=year):
                self.assertTrue(fall.startswith(f"{year}-09-"))
                for archive in (previous, following):
                    if archive is not None:
                        self.assertRegex(archive, r"^\d{4}-(0[5-8])-\d{2}$")

    def test_unknown_year_is_an_error(self):
        with self.assertRaises(ValueError):
            gtfs_archives.gtfs_archives_for(2010)

    def test_download_url(self):
        self.assertEqual(
            gtfs_archives.gtfs_archive_url("2023-09-03"),
            "https://wtlivewpg.com/Pages/gtfs/2023-09-03.zip",
        )

    def test_stops_and_routes_share_the_raw_archives(self):
        self.assertEqual(paths.STOPS_DIRS["raw"], paths.GTFS_RAW_DIR)
        self.assertEqual(paths.ROUTES_DIRS["raw"], paths.GTFS_RAW_DIR)

    def test_academic_year_of(self):
        self.assertEqual(months.academic_year_of(2023, 9), 2023)
        self.assertEqual(months.academic_year_of(2024, 4), 2023)


class TestDownload(TestCase):
    def test_downloads_an_archive(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)

            def save_zip(url, destination):
                self.assertTrue(url.endswith("/2023-09-03.zip"))
                make_zip(destination, {"stops.txt": "stop_id\n1\n"})

            with mock.patch.object(urllib.request, "urlretrieve", side_effect=save_zip):
                path, status = gtfs_archives.download_gtfs_archive("2023-09-03", raw_dir)
            self.assertEqual((path, status), (raw_dir / "2023-09-03.zip", "downloaded"))

    def test_existing_archive_is_not_downloaded_again(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            (raw_dir / "2023-09-03.zip").write_bytes(b"zip")
            with mock.patch.object(urllib.request, "urlretrieve") as retrieve:
                path, status = gtfs_archives.download_gtfs_archive("2023-09-03", raw_dir)
            retrieve.assert_not_called()
            self.assertEqual((path.name, status), ("2023-09-03.zip", "skipped"))

    def test_failed_download_leaves_no_archive(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)

            def fail(url, destination):
                Path(destination).write_bytes(b"half")
                raise urllib.error.URLError("offline")

            with mock.patch.object(urllib.request, "urlretrieve", side_effect=fail):
                with self.assertRaises(RuntimeError):
                    gtfs_archives.download_gtfs_archive("2023-09-03", raw_dir)
            self.assertEqual(list(raw_dir.iterdir()), [])

    def test_year_download_skips_unpublished_seasons(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            downloaded = []

            def save_zip(url, destination):
                downloaded.append(url.rsplit("/", 1)[1])
                make_zip(destination, {"stops.txt": "stop_id\n1\n"})

            output = io.StringIO()
            with (
                mock.patch.object(urllib.request, "urlretrieve", side_effect=save_zip),
                redirect_stdout(output),
            ):
                paths, missing = gtfs_archives.download_gtfs_year(2023, "Test", raw_dir)
            # Archives download at the same time; paths still come back in season order.
            self.assertCountEqual(downloaded, ["2023-06-18.zip", "2023-09-03.zip"])
            self.assertEqual([p.name for p in paths], ["2023-06-18.zip", "2023-09-03.zip"])
            self.assertEqual(missing, ["Next Summer"])
            self.assertIn("Test Success: 2023-06-18.zip (Previous Summer)", output.getvalue())

    def test_published_archives_must_be_downloaded(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            (raw_dir / "2023-09-03.zip").write_bytes(b"zip")
            with self.assertRaises(FileNotFoundError) as error:
                gtfs_archives.published_gtfs_archives(2023, raw_dir)
            self.assertIn("2023-06-18.zip", str(error.exception))
            (raw_dir / "2023-06-18.zip").write_bytes(b"zip")
            self.assertEqual(
                [archive for archive, _path in gtfs_archives.published_gtfs_archives(2023, raw_dir)],
                ["2023-06-18", "2023-09-03"],
            )


class TestExtract(TestCase):
    def test_extracts_a_member_named_by_its_archive(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            zip_path = root / "2023-09-03.zip"
            make_zip(zip_path, {"folder/trips.txt": "route_id\n1\n"})
            path = gtfs_records.extract_gtfs_file(zip_path, "trips.txt", root / "staging")
            self.assertEqual(path, root / "staging" / "trips-2023-09-03.txt")
            self.assertEqual(path.read_text(encoding="utf-8"), "route_id\n1\n")

    def test_missing_member_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = Path(tmpdir) / "2023-09-03.zip"
            make_zip(zip_path, {"routes.txt": "x"})
            with self.assertRaises(FileNotFoundError):
                gtfs_records.extract_gtfs_file(zip_path, "stops.txt", Path(tmpdir))

    def test_bad_zip_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = Path(tmpdir) / "2023-09-03.zip"
            zip_path.write_bytes(b"not a zip")
            with self.assertRaises(ValueError):
                gtfs_records.extract_gtfs_file(zip_path, "stops.txt", Path(tmpdir))


class TestUnion(TestCase):
    def test_composite_key_newest_archive_wins(self):
        older = ("2023-06-18", ["a", "b", "v"], [{"a": "1", "b": "x", "v": "old"}, {"a": "1", "b": "y", "v": "kept"}])
        newer = ("2023-09-03", ["a", "b", "v"], [{"a": "1", "b": "x", "v": "new"}])
        columns, rows = gtfs_records.union_gtfs_records([newer, older], ("a", "b"), set(), {"a": "A"})
        self.assertEqual(columns, ["A", "B", "V", "Source Archive"])
        self.assertEqual(rows, [
            {"A": "1", "B": "x", "V": "new", "Source Archive": "2023-09-03"},
            {"A": "1", "B": "y", "V": "kept", "Source Archive": "2023-06-18"},
        ])

    def test_missing_key_column_is_an_error(self):
        with self.assertRaises(ValueError):
            gtfs_records.union_gtfs_records([("2023-09-03", ["a"], [])], ("a", "b"), set(), {})


if __name__ == "__main__":
    import unittest

    unittest.main()
