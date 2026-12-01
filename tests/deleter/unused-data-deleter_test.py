"""Tests for the unused-data deleter: everything under data/ but db/ goes."""

import io
import os
import stat
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import load_script
from utils import paths

deleter = load_script("deleter/unused-data-deleter.py")


def touch(path, size=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


class TestUnusedDataDeleter(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data = Path(self.temp_dir.name) / "data"
        self.kept = (self.data / "db",)
        touch(self.data / "processed" / "stops" / "Stops-With-Neighborhoods-2023.csv", 10)
        touch(self.data / "db" / "BusStop.csv", 20)
        touch(self.data / "raw" / "gtfs" / "2023-09-03.zip", 100)
        touch(self.data / "raw" / "transit" / "on_time_performance_2023_09.zip.partial", 5)
        touch(self.data / "staging" / "stops" / "Stops-2023.csv", 50)
        touch(self.data / "staging" / "db" / "Performance-Destinations-2023-09.csv", 7)
        touch(self.data / "review" / "notes.csv", 3)
        touch(self.data / "loose-file.txt", 2)

    def tearDown(self):
        self.temp_dir.cleanup()

    def delete(self):
        return deleter.delete_unused_data(self.data, self.kept)

    def test_defaults_keep_only_db(self):
        self.assertEqual(deleter.KEPT_DIRS, (paths.DB_DIRS["processed"],))

    def test_deletes_everything_but_db(self):
        deleted, files, size, failures = self.delete()
        self.assertEqual(deleted, ["loose-file.txt", "processed", "raw", "review", "staging"])
        self.assertEqual((files, size, failures), (7, 177, []))
        self.assertEqual(sorted(p.name for p in self.data.iterdir()), ["db"])
        self.assertTrue((self.data / "db" / "BusStop.csv").is_file())

    def test_read_only_folders_are_deleted(self):
        folders = [self.data / "raw", self.data / "raw" / "gtfs", self.data / "staging" / "stops"]
        for folder in folders:
            os.chmod(folder, stat.S_IREAD)
        deleted, _files, _size, failures = self.delete()
        self.assertEqual(failures, [])
        self.assertIn("raw", deleted)
        self.assertFalse((self.data / "raw").exists())
        self.assertFalse((self.data / "staging").exists())

    def test_running_again_deletes_nothing(self):
        self.delete()
        self.assertEqual(self.delete(), ([], 0, 0, []))

    def test_missing_data_directory_deletes_nothing(self):
        self.assertEqual(
            deleter.delete_unused_data(self.data / "none", (self.data / "none" / "processed",)),
            ([], 0, 0, []),
        )

    def test_read_only_files_are_reported_not_forced(self):
        path = self.data / "raw" / "gtfs" / "2023-09-03.zip"
        os.chmod(path, stat.S_IREAD)
        deleted, _files, _size, failures = self.delete()
        self.assertTrue(path.exists())
        self.assertEqual([failure.split(":")[0] for failure in failures], ["raw"])
        self.assertNotIn("raw", deleted)
        self.assertFalse((self.data / "staging").exists())

    def test_kept_directory_must_be_directly_under_data(self):
        with self.assertRaises(ValueError):
            deleter.delete_unused_data(self.data, (self.data / "db" / "stops",))

    def test_a_failure_is_reported_and_the_rest_is_still_deleted(self):
        real = deleter.delete_entry

        def flaky(entry):
            if entry.name == "raw":
                raise PermissionError("in use")
            real(entry)

        with mock.patch.object(deleter, "delete_entry", side_effect=flaky):
            deleted, _files, _size, failures = self.delete()
        self.assertEqual(deleted, ["loose-file.txt", "processed", "review", "staging"])
        self.assertEqual(failures, ["raw: in use"])
        self.assertTrue((self.data / "raw").exists())

    def test_main_reports_what_was_deleted(self):
        output = io.StringIO()
        with (
            mock.patch.object(deleter, "delete_unused_data", return_value=(["raw", "staging"], 3, 3 * 1024 * 1024, [])),
            redirect_stdout(output),
        ):
            self.assertEqual(deleter.main(), 0)
        self.assertEqual(
            output.getvalue().strip(),
            "Unused Data Deleter Success: deleted 3 file(s), 3.0 MB, from data/raw, data/staging; "
            "data/db/ kept.",
        )

    def test_main_reports_failures(self):
        output = io.StringIO()
        with (
            mock.patch.object(deleter, "delete_unused_data", return_value=([], 0, 0, ["raw: in use"])),
            redirect_stdout(output),
        ):
            self.assertEqual(deleter.main(), 1)
        self.assertIn("Unused Data Deleter Failure: nothing to delete; could not delete: raw: in use.", output.getvalue())

    def test_sizes(self):
        self.assertEqual(deleter.describe_size(512), "512 bytes")
        self.assertEqual(deleter.describe_size(1536), "1.5 KB")
        self.assertEqual(deleter.describe_size(5 * 1024 ** 3), "5.0 GB")


if __name__ == "__main__":
    import unittest

    unittest.main()
