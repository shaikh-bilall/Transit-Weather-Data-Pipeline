"""Tests for the routes cleaner: route/destination pairs from routes.txt and trips.txt."""

import io
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from db_support import load_script

route_cleaner = load_script("cleaner/route-cleaner.py")

ROUTES_HEADER = "route_id,route_short_name,route_long_name,route_type,route_url,route_color,route_text_color,route_sort_order\n"
TRIPS_HEADER = "route_id,service_id,trip_id,trip_headsign,direction_id,block_id,shape_id,wheelchair_accessible\n"


def make_zip(path, members):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in members.items():
            archive.writestr(name, text)


def trip(route_id, headsign, trip_id="1"):
    return f"{route_id},S,{trip_id},{headsign},0,B,SH,1\n"


def read(path):
    return Path(path).read_text(encoding="utf-8")


class TestRoutesCleaner(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def archive(self, name, routes, trips):
        make_zip(
            self.root / "raw" / f"{name}.zip",
            {"routes.txt": ROUTES_HEADER + routes, "trips.txt": TRIPS_HEADER + trips},
        )

    def clean(self, year=2023):
        return route_cleaner.clean_routes(
            year, self.root / "raw", self.root / "staging", self.root / "processed"
        )

    def test_destinations_are_trip_headsigns_unioned_over_archives(self):
        self.archive(
            "2023-06-18",
            "24,24,Ness Express,3,u,c,t,1\n77,77,Crosstown North,3,u,c,t,2\n",
            trip("24", "Unicity") + trip("24", "Unicity", "2") + trip("77", "Polo Park"),
        )
        self.archive(
            "2023-09-03",
            "24,24,Ness Super Express,3,u,c,t,1\n",
            trip("24", "Unicity") + trip("24", " City Hall "),
        )
        path, count, empty, archives = self.clean()
        self.assertEqual((path.name, count, empty), ("Routes-2023.csv", 3, 0))
        self.assertEqual(archives, ["2023-06-18", "2023-09-03"])
        self.assertEqual(
            read(path),
            "Route Number,Route Destination,Route Long Name,Route Type,Source Archive\n"
            "24,City Hall,Ness Super Express,3,2023-09-03\n"
            "24,Unicity,Ness Super Express,3,2023-09-03\n"
            "77,Polo Park,Crosstown North,3,2023-06-18\n",
        )
        self.assertTrue((self.root / "staging" / "trips-2023-06-18.txt").is_file())
        self.assertTrue((self.root / "staging" / "routes-2023-09-03.txt").is_file())

    def test_empty_headsigns_are_left_out_and_counted(self):
        self.archive("2023-06-18", "24,24,Ness,3,u,c,t,1\n", trip("24", "Unicity"))
        self.archive("2023-09-03", "24,24,Ness,3,u,c,t,1\n", trip("24", "") + trip("24", " ", "2"))
        _path, count, empty, _archives = self.clean()
        self.assertEqual((count, empty), (1, 2))

    def test_trip_of_an_unknown_route_is_an_error(self):
        self.archive("2023-06-18", "24,24,Ness,3,u,c,t,1\n", trip("99", "Nowhere"))
        self.archive("2023-09-03", "24,24,Ness,3,u,c,t,1\n", trip("24", "Unicity"))
        with self.assertRaises(ValueError) as error:
            self.clean()
        self.assertIn("'99'", str(error.exception))

    def test_trips_without_a_headsign_column_is_an_error(self):
        make_zip(self.root / "raw" / "2023-06-18.zip", {"routes.txt": ROUTES_HEADER, "trips.txt": "route_id\n24\n"})
        self.archive("2023-09-03", "24,24,Ness,3,u,c,t,1\n", trip("24", "Unicity"))
        with self.assertRaises(ValueError):
            self.clean()

    def test_archive_without_trips_is_an_error(self):
        make_zip(self.root / "raw" / "2023-06-18.zip", {"routes.txt": ROUTES_HEADER})
        self.archive("2023-09-03", "24,24,Ness,3,u,c,t,1\n", trip("24", "Unicity"))
        with self.assertRaises(FileNotFoundError):
            self.clean()

    def test_main_writes_the_processed_routes(self):
        self.archive("2023-06-18", "24,24,Ness,3,u,c,t,1\n", trip("24", "Unicity"))
        self.archive("2023-09-03", "24,24,Ness,3,u,c,t,1\n", trip("24", "") + trip("24", "Unicity"))
        output = io.StringIO()
        with (
            mock.patch.object(
                route_cleaner.clean_routes,
                "__defaults__",
                (self.root / "raw", self.root / "staging", self.root / "processed"),
            ),
            redirect_stdout(output),
        ):
            route_cleaner.main(["--year", "2023"])
        self.assertTrue((self.root / "processed" / "Routes-2023.csv").is_file())
        self.assertIn("Routes-2023.csv (1 route/destination pairs", output.getvalue())
        self.assertIn("1 trip(s) with an empty headsign were left out.", output.getvalue())

    def test_main_fails_when_an_archive_was_not_downloaded(self):
        output = io.StringIO()
        with (
            mock.patch.object(
                route_cleaner.clean_routes,
                "__defaults__",
                (self.root / "raw", self.root / "staging", self.root / "processed"),
            ),
            redirect_stdout(output),
            self.assertRaises(SystemExit) as exit_info,
        ):
            route_cleaner.main(["--year", "2023"])
        self.assertEqual(exit_info.exception.code, 1)
        self.assertIn("Routes Cleaner Failure", output.getvalue())


if __name__ == "__main__":
    import unittest

    unittest.main()
