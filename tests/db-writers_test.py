"""Tests for the data/db/ writers (static, weather, transit, pass-up)."""

import csv
import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from db_support import SCHEMA_SQL, load_script, requires_schema, write_csv

static_writer = load_script("writer/db-static-writer.py")
weather_writer = load_script("writer/db-weather-writer.py")
transit_writer = load_script("writer/db-transit-writer.py")
passup_writer = load_script("writer/db-passup-writer.py")

TRANSIT_HEADER = ["Row ID", "Stop Number", "Route Number", "Route Name", "Route Destination",
                  "Day Type", "Scheduled Date", "Scheduled Time", "Deviation", "Longitude", "Latitude"]
WEATHER_HEADER = ["Station Longitude", "Station Latitude", "Station Name", "Station Climate ID", "Date",
                  "Time (LST)", "Temperature (Celsius)", "Precipitation (mm)", "Wind Chill", "Snow On Ground (cm)"]
RESOLVED_HEADER = ["Pass-Up ID", "Pass-Up Type", "Date", "Time", "Route Number", "Route Name",
                   "Route Destination", "Longitude", "Latitude", "Neighborhood Name",
                   "Pass-Up Route Label", "Route Resolution"]
ROUTES_HEADER = ["Route Number", "Route Destination", "Route Long Name", "Source Archive"]


def write_weather_hours(db_dir, year, month, days):
    """Write a TimeAndWeather shard with every hour of the given days."""
    write_csv(Path(db_dir) / f"TimeAndWeather-{year:04d}-{month:02d}.csv",
              ["Date", "Time", "Temperature", "SnowOnGround", "WindChill", "Precipitation"],
              [[f"{year:04d}-{month:02d}-{day:02d}", f"{hour:02d}:00:00", "", "", "", ""]
               for day in days for hour in range(24)])


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


class WriterTestCase(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.db_dir = self.root / "db"

    def tearDown(self):
        self.temp_dir.cleanup()


STOP_HEADER = ["Stop Number", "Stop Name", "Neighborhood Name", "Longitude", "Latitude"]


@requires_schema
class TestStaticWriter(WriterTestCase):
    def setUp(self):
        super().setUp()
        self.stops_dir = self.root / "stops"
        self.routes_dir = self.root / "routes"
        self.write_routes(2023, [["24", "Unicity", "Ness Express", "2023-09-03"]])

    def write_neighborhoods(self):
        neighborhoods = self.root / "Neighborhoods.csv"
        neighborhoods.write_text(
            '﻿"ID","Name","Location"\n"1288","Downtown","MULTIPOLYGON (((-97.1 49.8, -97.2 49.8, -97.1 49.8)))"\n',
            encoding="utf-8",
        )
        return neighborhoods

    def write_year(self, year, rows):
        write_csv(self.stops_dir / f"Stops-With-Neighborhoods-{year}.csv", STOP_HEADER, rows)

    def write_routes(self, year, rows):
        write_csv(self.routes_dir / f"Routes-{year}.csv", ROUTES_HEADER, rows)

    def write(self):
        return static_writer.write_static_tables(
            SCHEMA_SQL, self.write_neighborhoods(), self.stops_dir, self.db_dir, self.routes_dir
        )

    def bus_stops(self):
        return read_rows(self.db_dir / "BusStop.csv")

    def test_writes_every_table_in_schema_shape(self):
        self.write_year(2023, [["00123", "Northbound Main at Broadway", "Downtown", "-97.13951848252839", "49.87126079164335"]])
        counts, years, filters = self.write()

        self.assertEqual(counts, {"Neighborhood": 1, "BusStop": 1, "BusRoute": 1})
        self.assertEqual({n: f.dropped_rows for n, f in filters.items()},
                         {"Neighborhood": 0, "BusStop": 0, "BusRoute": 0})
        self.assertEqual(years, {"stops": [2023], "routes": [2023]})
        self.assertEqual(read_rows(self.db_dir / "Neighborhood.csv"), [
            ["Name", "NeighborhoodID", "Polygon"],
            ["Downtown", "1288", "MULTIPOLYGON (((-97.1 49.8, -97.2 49.8, -97.1 49.8)))"],
        ])
        self.assertEqual(self.bus_stops(), [
            ["StopNumber", "StopName", "Latitude", "Longitude", "NeighborhoodName"],
            ["00123", "Northbound Main at Broadway", "49.87126079164335", "-97.13951848252839", "Downtown"],
        ])
        self.assertEqual(read_rows(self.db_dir / "BusRoute.csv"), [
            ["RouteNumber", "RouteDestination"],
            ["24", "Unicity"],
        ])
        self.assertFalse((self.db_dir / "Neighborhood.csv").read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_bus_stop_is_the_union_of_every_year_with_the_newest_winning(self):
        self.write_year(2022, [
            ["10001", "Old name", "Downtown", "-97.10", "49.80"],
            ["20002", "Retired in 2023", "Downtown", "-97.20", "49.90"],
        ])
        self.write_year(2023, [
            ["10001", "New name", "Downtown", "-97.11", "49.81"],
            ["30003", "Opened in 2023", "Downtown", "-97.30", "49.95"],
        ])
        _counts, years, _filters = self.write()
        self.assertEqual(years["stops"], [2022, 2023])
        self.assertEqual(self.bus_stops()[1:], [
            ["10001", "New name", "49.81", "-97.11", "Downtown"],
            ["20002", "Retired in 2023", "49.90", "-97.20", "Downtown"],
            ["30003", "Opened in 2023", "49.95", "-97.30", "Downtown"],
        ])

    def test_bus_route_is_the_union_of_every_years_pairs(self):
        self.write_year(2023, [["1", "A", "Downtown", "-97.1", "49.8"]])
        self.write_routes(2022, [
            ["24", "Unicity", "Ness Express", "2022-09-04"],
            ["24", "Westwood", "Ness Express", "2022-09-04"],
        ])
        self.write_routes(2023, [
            ["24", "Unicity", "Ness Super Express", "2023-09-03"],
            ["BLUE", "Downtown", "", "2023-09-03"],
        ])
        _counts, years, _filters = self.write()
        self.assertEqual(years["routes"], [2022, 2023])
        self.assertEqual(read_rows(self.db_dir / "BusRoute.csv")[1:], [
            ["24", "Unicity"], ["24", "Westwood"], ["BLUE", "Downtown"],
        ])

    def test_routes_already_in_bus_route_are_kept(self):
        self.write_year(2023, [["1", "A", "Downtown", "-97.1", "49.8"]])
        self.write_routes(2022, [["11", "Polo Park", "Portage", "2022-09-04"]])
        self.write()
        (self.routes_dir / "Routes-2022.csv").unlink()
        self.write()
        self.assertEqual(read_rows(self.db_dir / "BusRoute.csv")[1:], [["11", "Polo Park"], ["24", "Unicity"]])

    def test_no_yearly_routes_is_an_error(self):
        self.write_year(2023, [["1", "A", "Downtown", "-97.1", "49.8"]])
        (self.routes_dir / "Routes-2023.csv").unlink()
        with self.assertRaises(FileNotFoundError):
            self.write()

    def test_stops_already_in_bus_stop_are_kept(self):
        self.write_year(2022, [["20002", "Only in 2022", "Downtown", "-97.20", "49.90"]])
        self.write()
        (self.stops_dir / "Stops-With-Neighborhoods-2022.csv").unlink()
        self.write_year(2023, [["30003", "Only in 2023", "Downtown", "-97.30", "49.95"]])
        self.write()
        self.assertEqual([row[0] for row in self.bus_stops()[1:]], ["20002", "30003"])

    def test_other_files_in_the_stops_directory_are_ignored(self):
        self.write_year(2023, [["1", "A", "Downtown", "-97.1", "49.8"]])
        write_csv(self.stops_dir / "Stops-With-Neighborhoods.csv", STOP_HEADER, [["2", "B", "Downtown", "0", "0"]])
        write_csv(self.routes_dir / "Routes.csv", ROUTES_HEADER, [["9", "Old", "", ""]])
        self.write()
        self.assertEqual([row[0] for row in self.bus_stops()[1:]], ["1"])
        self.assertEqual(read_rows(self.db_dir / "BusRoute.csv")[1:], [["24", "Unicity"]])

    def test_stops_without_a_neighborhood_in_neighborhood_are_dropped(self):
        self.write_year(2023, [
            ["00123", "No neighborhood", "", "-97.1", "49.8"],
            ["00124", "Unknown neighborhood", "Atlantis", "-97.1", "49.8"],
            ["00125", "Kept", "Downtown", "-97.1", "49.8"],
        ])
        counts, _years, filters = self.write()
        self.assertEqual([row[0] for row in self.bus_stops()[1:]], ["00125"])
        self.assertEqual(counts["BusStop"], 1)
        self.assertEqual(filters["BusStop"].dropped_rows, 2)
        self.assertIn("(NeighborhoodName) not in Neighborhood: 2 row(s)", filters["BusStop"].describe())

    def test_stop_already_in_bus_stop_is_dropped_once_its_neighborhood_is_gone(self):
        write_csv(self.db_dir / "BusStop.csv",
                  ["StopNumber", "StopName", "Latitude", "Longitude", "NeighborhoodName"],
                  [["99999", "Old", "49.8", "-97.1", "Gone"]])
        self.write_year(2023, [["00125", "Kept", "Downtown", "-97.1", "49.8"]])
        self.write()
        self.assertEqual([row[0] for row in self.bus_stops()[1:]], ["00125"])

    def test_no_yearly_stops_is_an_error(self):
        with self.assertRaises(FileNotFoundError):
            self.write()

    def test_missing_neighborhoods_is_an_error(self):
        self.write_year(2023, [["1", "A", "Downtown", "-97.1", "49.8"]])
        with self.assertRaises(FileNotFoundError):
            static_writer.write_static_tables(
                SCHEMA_SQL, self.root / "none.csv", self.stops_dir, self.db_dir, self.routes_dir
            )

    def test_missing_source_column_is_an_error(self):
        write_csv(self.stops_dir / "Stops-With-Neighborhoods-2023.csv", ["Stop Number", "Stop Name"], [["1", "x"]])
        with self.assertRaises(ValueError):
            self.write()


@requires_schema
class TestWeatherWriter(WriterTestCase):
    def write_source(self, rows):
        path = self.root / weather_writer.input_filename(2023, 9)
        write_csv(path, WEATHER_HEADER, rows, encoding="utf-8-sig")

    def test_drops_station_columns_and_converts_time(self):
        self.write_source([
            ["-97.25", "49.92", "WINNIPEG A CS", "502S001", "2023-09-01", "00:00", "22.8", "0.0", "", ""],
            ["-97.25", "49.92", "WINNIPEG A CS", "502S001", "2023-09-01", "01:00", "", "", "-6", "5.0"],
        ])
        name, count = weather_writer.write_weather_month(2023, 9, SCHEMA_SQL, self.root, self.db_dir)

        self.assertEqual((name, count), ("TimeAndWeather-2023-09.csv", 2))
        rows = read_rows(self.db_dir / name)
        self.assertEqual(rows[0], ["Date", "Time", "Temperature", "SnowOnGround", "WindChill", "Precipitation"])
        self.assertEqual(rows[1], ["2023-09-01", "00:00:00", "22.8", "", "", "0.0"])
        self.assertEqual(rows[2], ["2023-09-01", "01:00:00", "", "5.0", "-6", ""])
        self.assertFalse((self.db_dir / name).read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_row_from_another_month_is_an_error(self):
        self.write_source([["-97.25", "49.92", "W", "5", "2023-10-01", "00:00", "1", "0", "", ""]])
        with self.assertRaises(ValueError):
            weather_writer.write_weather_month(2023, 9, SCHEMA_SQL, self.root, self.db_dir)
        self.assertFalse((self.db_dir / "TimeAndWeather-2023-09.csv").exists())


def transit_row(row_id, stop, route, destination, date="2023-09-01", time="06:31:20", deviation="58"):
    return [row_id, stop, route, "Route name", destination, "Weekday", date, time, deviation, "0", "0"]


@requires_schema
class TestTransitWriter(WriterTestCase):
    def setUp(self):
        super().setUp()
        self.routes_csv = self.root / "Routes-2023.csv"
        write_csv(self.routes_csv, ROUTES_HEADER, [
            ["24", "Unicity", "Ness Express", "2023-09-03"],
            ["24", "City Hall", "Ness Express", "2023-09-03"],
            ["55", "University of Winnipeg via Meadowood", "St. Anne's", "2023-09-03"],
            ["55", "University of Winnipeg via Dakota", "St. Anne's", "2023-09-03"],
            ["BLUE", "Downtown", "", "2023-09-03"],
        ])
        write_csv(self.db_dir / "BusStop.csv",
                  ["StopNumber", "StopName", "Latitude", "Longitude", "NeighborhoodName"],
                  [["20142", "A", "49.8", "-97.1", "Downtown"], ["10001", "B", "49.8", "-97.1", "Downtown"]])
        write_csv(self.db_dir / "BusRoute.csv", ["RouteNumber", "RouteDestination"],
                  [row[:2] for row in read_rows(self.routes_csv)[1:]])
        for year, month in ((2023, 9), (2023, 10), (2024, 1)):
            write_weather_hours(self.db_dir, year, month, days=(1, 2))

    def write_month(self, year, month, rows):
        write_csv(self.root / "transit" / transit_writer.input_filename(year, month), TRANSIT_HEADER, rows)

    def write(self, year=2023, month=9):
        return transit_writer.write_transit_month(
            year, month, SCHEMA_SQL, self.root / "transit", self.db_dir, self.root / "staging",
            self.routes_csv,
        )

    def performance(self, year=2023, month=9):
        return read_rows(self.db_dir / f"Performance-{year}-{month:02d}.csv")

    def test_performance_shape_and_hour(self):
        self.write_month(2023, 9, [transit_row("1", "20142", "24", "Unicity")])
        stats = self.write()
        self.assertEqual(self.performance(), [
            ["RouteNumber", "RouteDestination", "StopNumber", "Date", "Time", "ScheduledTime", "Deviation"],
            ["24", "Unicity", "20142", "2023-09-01", "06:00:00", "06:31:20", "58"],
        ])
        self.assertEqual((stats["written"], stats["discarded"]), (1, 0))

    def test_partial_match_is_written_with_the_bus_route_destination(self):
        self.write_month(2023, 9, [transit_row("1", "20142", "55", "via Meadowood")])
        self.write()
        self.assertEqual(self.performance()[1][:2], ["55", "University of Winnipeg via Meadowood"])

    def test_unmatched_ambiguous_and_unknown_rows_are_discarded(self):
        self.write_month(2023, 9, [
            transit_row("1", "20142", "24", "Unicity"),
            transit_row("2", "20142", "24", "Polo Park"),          # no match
            transit_row("3", "20142", "55", "University of Winnipeg"),  # two matches
            transit_row("4", "20142", "211", "Downtown"),         # route not in BusRoute
            transit_row("5", "20142", "24", "Polo Park"),
        ])
        stats = self.write()
        self.assertEqual((stats["written"], stats["discarded"]), (1, 4))
        self.assertEqual(len(self.performance()), 2)
        self.assertEqual(stats["discarded_pairs"], [
            ("24", "Polo Park", "no match", 2),
            ("211", "Downtown", "route not in BusRoute", 1),
            ("55", "University of Winnipeg", "ambiguous", 1),
        ])
        self.assertEqual(read_rows(self.root / "staging" / "Performance-Destinations-2023-09.csv"), [
            ["RouteNumber", "SourceDestination", "RouteDestination", "Match", "Rows"],
            ["211", "Downtown", "", "route not in BusRoute", "1"],
            ["24", "Polo Park", "", "no match", "2"],
            ["24", "Unicity", "Unicity", "exact", "1"],
            ["55", "University of Winnipeg", "", "ambiguous", "1"],
        ])
        self.assertEqual(read_rows(self.db_dir / "StoppedAt.csv")[1:], [["24", "Unicity", "20142"]])

    def test_rows_differing_only_in_row_id_are_all_written_for_the_database_to_drop(self):
        row = transit_row("1", "20142", "24", "Unicity")
        self.write_month(2023, 9, [row, ["2", *row[1:]]])
        self.assertEqual(self.write()["written"], 2)
        self.assertEqual(len(self.performance()), 3)

    def test_routes_default_to_the_months_academic_year(self):
        self.write_month(2024, 1, [transit_row("1", "10001", "BLUE", "Downtown", date="2024-01-02")])
        with mock.patch.object(transit_writer, "ROUTES_DIR", self.root):
            stats = transit_writer.write_transit_month(
                2024, 1, SCHEMA_SQL, self.root / "transit", self.db_dir, self.root / "staging"
            )
        self.assertEqual((stats["routes_file"], stats["written"]), ("Routes-2023.csv", 1))

    def test_missing_routes_csv_is_an_error(self):
        self.routes_csv.unlink()
        self.write_month(2023, 9, [])
        with self.assertRaises(FileNotFoundError):
            self.write()

    def test_bus_route_is_not_written_by_the_transit_writer(self):
        before = (self.db_dir / "BusRoute.csv").read_bytes()
        self.write_month(2023, 9, [transit_row("1", "20142", "24", "Unicity")])
        self.write()
        self.assertEqual((self.db_dir / "BusRoute.csv").read_bytes(), before)

    def test_stopped_at_accumulates_across_months(self):
        self.write_month(2023, 9, [transit_row("1", "20142", "24", "Unicity")])
        self.write_month(2023, 10, [transit_row("2", "10001", "BLUE", "Downtown", date="2023-10-01")])
        self.write(2023, 9)
        self.write(2023, 10)
        self.write(2023, 9)  # re-running a month is harmless
        self.assertEqual(read_rows(self.db_dir / "StoppedAt.csv"), [
            ["RouteNumber", "RouteDestination", "StopNumber"],
            ["24", "Unicity", "20142"],
            ["BLUE", "Downtown", "10001"],
        ])

    def test_date_outside_the_month_is_an_error(self):
        self.write_month(2023, 9, [transit_row("1", "20142", "24", "Unicity", date="2023-10-01")])
        with self.assertRaises(ValueError):
            self.write()

    def test_non_iso_date_is_an_error_not_a_guess(self):
        self.write_month(2023, 9, [transit_row("1", "20142", "24", "Unicity", date="09/01/2023", time="06:31")])
        with self.assertRaises(ValueError) as caught:
            self.write()
        self.assertIn("09/01/2023", str(caught.exception))

    def test_minutes_only_time_gets_seconds(self):
        self.write_month(2023, 9, [transit_row("1", "20142", "24", "Unicity", time="06:31")])
        self.write()
        self.assertEqual(self.performance()[1][4:6], ["06:00:00", "06:31:00"])

    def test_rows_failing_another_foreign_key_are_dropped(self):
        self.write_month(2023, 9, [
            transit_row("1", "20142", "24", "Unicity"),
            transit_row("2", "62043", "24", "Unicity"),                     # stop not in BusStop
            transit_row("3", "20142", "24", "Unicity", date="2023-09-03"),  # hour not in TimeAndWeather
        ])
        stats = self.write()
        self.assertEqual((stats["written"], stats["discarded"], stats["fk_dropped"]), (1, 0, 2))
        self.assertEqual([row[2] for row in self.performance()[1:]], ["20142"])
        self.assertIn("(StopNumber) not in BusStop: 1 row(s) [62043 x1]", stats["fk_dropped_detail"])
        self.assertIn("(Date, Time) not in TimeAndWeather", stats["fk_dropped_detail"])
        self.assertEqual(read_rows(self.db_dir / "StoppedAt.csv")[1:], [["24", "Unicity", "20142"]])

    def test_stale_stopped_at_rows_failing_a_foreign_key_are_dropped(self):
        write_csv(self.db_dir / "StoppedAt.csv", ["RouteNumber", "RouteDestination", "StopNumber"],
                  [["24", "Unicity", "62043"]])
        self.write_month(2023, 9, [transit_row("1", "20142", "24", "Unicity")])
        stats = self.write()
        self.assertEqual(read_rows(self.db_dir / "StoppedAt.csv")[1:], [["24", "Unicity", "20142"]])
        self.assertIn("62043", stats["stopped_at_dropped"])

    def test_missing_time_and_weather_shard_is_an_error(self):
        (self.db_dir / "TimeAndWeather-2023-09.csv").unlink()
        self.write_month(2023, 9, [transit_row("1", "20142", "24", "Unicity")])
        with self.assertRaises(FileNotFoundError):
            self.write()

    def test_main_reports_discarded_rows_as_success(self):
        output = io.StringIO()
        stats = {"file": "Performance-2023-09.csv", "written": 1, "discarded": 2, "stopped_at": 1,
                 "routes_file": "Routes-2023.csv", "destinations_file": "Performance-Destinations-2023-09.csv",
                 "discarded_pairs": [("24", "Polo Park", "no match", 2)]}
        with (
            mock.patch.object(transit_writer, "write_transit_month", return_value=stats),
            redirect_stdout(output),
        ):
            transit_writer.main(["--year", "2023", "--month", "9"])
        text = output.getvalue()
        self.assertEqual(len(text.strip().splitlines()), 1)
        self.assertIn("Database Transit Writer Success", text)
        self.assertIn("2 row(s)", text)
        self.assertIn("24 'Polo Park' x2 (no match)", text)


@requires_schema
class TestPassupWriter(WriterTestCase):
    def setUp(self):
        super().setUp()
        write_weather_hours(self.db_dir, 2023, 9, days=(6,))
        write_csv(self.db_dir / "BusRoute.csv", ["RouteNumber", "RouteDestination"],
                  [["24", "Unicity"], ["BLUE", "Downtown"]])
        write_csv(self.db_dir / "Neighborhood.csv", ["Name", "NeighborhoodID", "Polygon"],
                  [["Montcalm", "1", "P"], ["X", "2", "P"]])

    def write_source(self, rows):
        write_csv(self.root / passup_writer.input_filename(2023, 9), RESOLVED_HEADER, rows)

    def test_converts_date_and_time_and_drops_trace_columns(self):
        self.write_source([
            ["3754446", "Full Bus Pass-Up", "09/06/2023", "07:34:55 PM", "BLUE", "", "Downtown",
             "-97.1568719984161", "49.8153558308521", "Montcalm", "To Downtown", "partial"],
            ["3754447", "Full Bus Pass-Up", "2023-09-06", "12:05:00 AM", "", "", "",
             "-97.5", "50.3", "", "", "no route"],
        ])
        name, count, discarded, fk_filter = passup_writer.write_passup_month(
            2023, 9, SCHEMA_SQL, self.root, self.db_dir)
        self.assertEqual((name, count, discarded, fk_filter.dropped_rows), ("PassUp-2023-09.csv", 2, 0, 0))
        self.assertEqual(read_rows(self.db_dir / name), [
            ["PassUpID", "PassUpType", "Date", "PassUpTime", "Time", "Longitude", "Latitude",
             "RouteNumber", "RouteDestination", "NeighborhoodName"],
            ["3754446", "Full Bus Pass-Up", "2023-09-06", "19:34:55", "19:00:00",
             "-97.1568719984161", "49.8153558308521", "BLUE", "Downtown", "Montcalm"],
            ["3754447", "Full Bus Pass-Up", "2023-09-06", "00:05:00", "00:00:00", "-97.5", "50.3", "", "", ""],
        ])

    def test_time_conversions(self):
        self.assertEqual(passup_writer.to_24_hour("12:00:00 PM"), "12:00:00")
        self.assertEqual(passup_writer.to_24_hour("07:34 AM"), "07:34:00")
        self.assertEqual(passup_writer.to_24_hour("17:20:34"), "17:20:34")
        self.assertEqual(passup_writer.to_iso_date("02/29/2024"), "2024-02-29")
        for bad in ("13/01/2024", "2024/01/01"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                passup_writer.to_iso_date(bad)

    def test_unmatched_pass_ups_are_discarded(self):
        self.write_source([
            ["1", "Full Bus Pass-Up", "09/06/2023", "07:34:55 AM", "24", "", "",
             "-97.1", "49.8", "X", "To Downtown", "no match"],
            ["2", "Full Bus Pass-Up", "09/06/2023", "07:35:55 AM", "55", "", "",
             "-97.1", "49.8", "X", "To University", "ambiguous"],
            ["3", "Full Bus Pass-Up", "09/06/2023", "07:36:55 AM", "24", "", "Unicity",
             "-97.1", "49.8", "X", "To Unicity", "exact"],
        ])
        _name, count, discarded, _filter = passup_writer.write_passup_month(
            2023, 9, SCHEMA_SQL, self.root, self.db_dir)
        self.assertEqual((count, discarded), (1, 2))
        self.assertEqual([row[0] for row in read_rows(self.db_dir / "PassUp-2023-09.csv")[1:]], ["3"])

    def test_pass_ups_failing_a_foreign_key_are_dropped(self):
        self.write_source([
            ["1", "Full Bus Pass-Up", "09/06/2023", "07:34:55 AM", "24", "", "Unicity",
             "-97.1", "49.8", "X", "To Unicity", "exact"],
            ["2", "Full Bus Pass-Up", "09/06/2023", "07:35:55 AM", "24", "", "Unicity",
             "-97.1", "49.8", "Atlantis", "To Unicity", "exact"],   # neighborhood unknown
            ["3", "Full Bus Pass-Up", "09/07/2023", "07:36:55 AM", "24", "", "Unicity",
             "-97.1", "49.8", "X", "To Unicity", "exact"],          # hour not in TimeAndWeather
            ["4", "Full Bus Pass-Up", "09/06/2023", "07:37:55 AM", "", "", "",
             "-97.1", "49.8", "", "", "no route"],                  # NULL keys are kept
        ])
        _name, count, discarded, fk_filter = passup_writer.write_passup_month(
            2023, 9, SCHEMA_SQL, self.root, self.db_dir)
        self.assertEqual((count, discarded, fk_filter.dropped_rows), (2, 0, 2))
        self.assertEqual([row[0] for row in read_rows(self.db_dir / "PassUp-2023-09.csv")[1:]], ["1", "4"])
        self.assertIn("(NeighborhoodName) not in Neighborhood", fk_filter.describe())
        self.assertIn("(Date, Time) not in TimeAndWeather", fk_filter.describe())

    def test_source_without_the_resolution_column_is_an_error(self):
        write_csv(self.root / passup_writer.input_filename(2023, 9), RESOLVED_HEADER[:-1], [])
        with self.assertRaises(ValueError):
            passup_writer.write_passup_month(2023, 9, SCHEMA_SQL, self.root, self.db_dir)

    def test_bad_time_names_the_line(self):
        self.write_source([["1", "T", "09/06/2023", "7pm", "24", "", "D", "0", "0", "", "D", "exact"]])
        with self.assertRaises(ValueError) as caught:
            passup_writer.write_passup_month(2023, 9, SCHEMA_SQL, self.root, self.db_dir)
        self.assertIn("line 2", str(caught.exception))


if __name__ == "__main__":
    import unittest

    unittest.main()
