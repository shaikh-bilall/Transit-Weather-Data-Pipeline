"""Tests for the data/db/ validator, one contract rule at a time."""

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

from support import (
    SCHEMA_SQL,
    build_valid_db,
    load_script,
    write_csv,
)

validator = load_script("validator/db-csv-validator.py")

PERFORMANCE_HEADER = ["RouteNumber", "RouteDestination", "StopNumber", "Date", "Time", "ScheduledTime", "Deviation"]
PASSUP_HEADER = ["PassUpID", "PassUpType", "Date", "PassUpTime", "Time", "Longitude", "Latitude",
                 "RouteNumber", "RouteDestination", "NeighborhoodName"]
WEATHER_HEADER = ["Date", "Time", "Temperature", "SnowOnGround", "WindChill", "Precipitation"]


class TestDbCsvValidator(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_dir = Path(self.temp_dir.name) / "db"
        build_valid_db(self.db_dir)

    def tearDown(self):
        self.temp_dir.cleanup()

    def validate(self, year=2023):
        errors, notes, _counts = validator.validate_db_data(year, self.db_dir, SCHEMA_SQL)
        return errors, notes

    def assertError(self, *fragments):
        errors, _notes = self.validate()
        matching = [e for e in errors if all(f in e for f in fragments)]
        self.assertTrue(matching, f"no error containing {fragments}; errors: {errors}")
        return matching[0]

    def write_performance(self, rows, suffix="2023-09"):
        write_csv(self.db_dir / f"Performance-{suffix}.csv", PERFORMANCE_HEADER, rows)

    def write_passups(self, rows, suffix="2023-09"):
        write_csv(self.db_dir / f"PassUp-{suffix}.csv", PASSUP_HEADER, rows)

    # ---------------------------------------------------------------- valid

    def test_valid_db_passes(self):
        errors, notes = self.validate()
        self.assertEqual(errors, [])
        self.assertEqual(notes, [])

    def test_counts_rows_per_table(self):
        _errors, _notes, counts = validator.validate_db_data(2023, self.db_dir, SCHEMA_SQL)
        self.assertEqual(counts["Performance"], 24)
        self.assertEqual(counts["BusStop"], 2)

    def test_missing_directory(self):
        errors, _notes, _counts = validator.validate_db_data(2023, self.db_dir / "missing", SCHEMA_SQL)
        self.assertTrue(any("does not exist" in e for e in errors))

    def test_missing_schema(self):
        errors, _notes, _counts = validator.validate_db_data(2023, self.db_dir, Path("missing.sql"))
        self.assertTrue(any("schema.sql" in e for e in errors))

    # ------------------------------------------------------- file names

    def test_missing_shard_of_the_year(self):
        (self.db_dir / "Performance-2024-01.csv").unlink()
        self.assertError("Performance-2024-01.csv", "is missing")

    def test_other_years_shards_are_not_required(self):
        errors, _notes = self.validate(2022)
        self.assertTrue(any("Performance-2022-09.csv" in e for e in errors))
        self.assertFalse(any("Performance-2023-09.csv: is missing" in e for e in errors))

    def test_missing_single_file_table(self):
        (self.db_dir / "StoppedAt.csv").unlink()
        self.assertError("StoppedAt.csv", "is missing")

    def test_category_lookup_must_be_absent(self):
        write_csv(self.db_dir / "CategoryLookUp.csv", ["Category", "StartTime", "EndTime"], [["Peak", "08:00:00", "18:00:00"]])
        self.assertError("CategoryLookUp.csv", "owned by the database")

    def test_stray_file_is_rejected(self):
        (self.db_dir / "Performance-2023-9.csv").write_text("x\n", encoding="utf-8")
        self.assertError("Performance-2023-9.csv", "not a table file")

    def test_partial_file_is_rejected(self):
        (self.db_dir / ".BusStop.csv.partial").write_text("x\n", encoding="utf-8")
        self.assertError(".BusStop.csv.partial", "not a table file")

    def test_single_file_of_a_sharded_table(self):
        write_csv(self.db_dir / "PassUp.csv", PASSUP_HEADER, [])
        self.assertError("PassUp.csv", "monthly shards")

    def test_shard_of_a_single_file_table(self):
        write_csv(self.db_dir / "BusStop-2023-09.csv", ["StopNumber"], [])
        self.assertError("BusStop-2023-09.csv", "single file")

    def test_row_outside_its_shard_month(self):
        self.write_performance([["11", "Polo Park", "10001", "2023-10-01", "08:00:00", "08:15:00", "1"]])
        self.assertError("Performance-2023-09.csv", "outside 2023-09")

    # ------------------------------------------------------- encoding/header

    def test_byte_order_mark(self):
        path = self.db_dir / "BusRoute.csv"
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        self.assertError("BusRoute.csv", "byte-order mark")

    def test_crlf_line_endings(self):
        path = self.db_dir / "BusRoute.csv"
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertError("BusRoute.csv", "carriage returns")

    def test_invalid_utf8(self):
        path = self.db_dir / "BusRoute.csv"
        path.write_bytes(path.read_bytes() + b"12,Caf\xe9,Name\n")
        self.assertError("BusRoute.csv", "not valid UTF-8")

    def test_category_column_must_be_absent(self):
        write_csv(self.db_dir / "TimeAndWeather-2023-09.csv", WEATHER_HEADER + ["Category"],
                  [["2023-09-01", "08:00:00", "", "", "", "", "Peak"], ["2023-09-01", "09:00:00", "", "", "", "", "Peak"]])
        self.assertError("TimeAndWeather-2023-09.csv", "Category", "database fills itself")

    def test_unknown_column(self):
        write_csv(self.db_dir / "TimeAndWeather-2023-09.csv", WEATHER_HEADER + ["Visibility"],
                  [["2023-09-01", "08:00:00", "", "", "", "", "10"]])
        self.assertError("TimeAndWeather-2023-09.csv", "not in schema.sql", "Visibility")

    def test_missing_column(self):
        write_csv(self.db_dir / "BusRoute.csv", ["RouteNumber"], [["11"]])
        self.assertError("BusRoute.csv", "missing", "RouteDestination")

    def test_header_is_case_sensitive(self):
        write_csv(self.db_dir / "BusRoute.csv", ["routenumber", "RouteDestination"], [["11", "Polo Park"]])
        self.assertError("BusRoute.csv", "not in schema.sql")

    def test_column_order_may_differ(self):
        write_csv(self.db_dir / "BusRoute.csv", ["RouteDestination", "RouteNumber"],
                  [["Polo Park", "11"], ["Downtown", "BLUE"]])
        self.assertEqual(self.validate()[0], [])

    def test_wrong_field_count(self):
        path = self.db_dir / "BusRoute.csv"
        path.write_text(path.read_text(encoding="utf-8") + "12,Extra,Field\n", encoding="utf-8", newline="")
        self.assertError("BusRoute.csv line 4", "fields instead of 2")

    def test_header_only_file(self):
        write_csv(self.db_dir / "BusRoute.csv", ["RouteNumber", "RouteDestination"], [])
        self.assertError("BusRoute.csv", "no data rows")

    # ------------------------------------------------------- values

    def test_non_iso_date(self):
        self.write_passups([[1, "Full Bus Pass-Up", "09/01/2023", "08:20:00", "08:00:00", "-97.14", "49.89", "11", "Polo Park", "Downtown"]])
        self.assertError("PassUp-2023-09.csv line 2", "Date is not a YYYY-MM-DD date", "'09/01/2023'")

    def test_impossible_date(self):
        write_csv(self.db_dir / "TimeAndWeather-2024-02.csv", WEATHER_HEADER, [["2024-02-30", "08:00:00", "", "", "", ""]])
        self.assertError("TimeAndWeather-2024-02.csv", "not a real calendar date")

    def test_twelve_hour_time(self):
        self.write_passups([[1, "Full Bus Pass-Up", "2023-09-01", "08:20:00 AM", "08:00:00", "-97.14", "49.89", "11", "Polo Park", "Downtown"]])
        self.assertError("PassUp-2023-09.csv", "PassUpTime is not a 24-hour HH:MM:SS time")

    def test_non_integer(self):
        self.write_performance([["11", "Polo Park", "10001", "2023-09-01", "08:00:00", "08:15:00", "12.5"]])
        self.assertError("Performance-2023-09.csv", "Deviation is not an integer")

    def test_non_numeric_float(self):
        write_csv(self.db_dir / "TimeAndWeather-2023-09.csv", WEATHER_HEADER,
                  [["2023-09-01", "08:00:00", "M", "", "", ""], ["2023-09-01", "09:00:00", "", "", "", ""]])
        self.assertError("TimeAndWeather-2023-09.csv", "Temperature is not a finite decimal")

    def test_varchar_too_long(self):
        write_csv(self.db_dir / "BusRoute.csv", ["RouteNumber", "RouteDestination"],
                  [["11", "Polo Park"], ["BLUE", "Downtown"], ["12", "x" * 101]])
        self.assertError("BusRoute.csv", "RouteDestination is longer than VARCHAR(100)")

    def test_trailing_whitespace(self):
        write_csv(self.db_dir / "BusRoute.csv", ["RouteNumber", "RouteDestination"],
                  [["11", "Polo Park"], ["BLUE", "Downtown"], ["12", "Unused "]])
        self.assertError("BusRoute.csv", "leading or trailing whitespace")

    def test_bus_stop_without_neighborhood(self):
        write_csv(self.db_dir / "BusStop.csv", ["StopNumber", "StopName", "Latitude", "Longitude", "NeighborhoodName"], [
            ["10001", "Northbound Main at Broadway", "49.89", "-97.14", "Downtown"],
            ["01002", "Westbound Portage at Arlington", "49.88", "-97.17", ""],
        ])
        self.assertError("BusStop.csv line 3", "NeighborhoodName is empty but NOT NULL")

    def test_empty_weather_value_is_an_error(self):
        write_csv(self.db_dir / "TimeAndWeather-2023-09.csv", WEATHER_HEADER, [
            ["2023-09-01", "08:00:00", "-12.5", "", "-20.0", "0.0"],
            ["2023-09-01", "09:00:00", "-11.0", "0.0", "-11.0", "0.2"],
        ])
        self.assertError("TimeAndWeather-2023-09.csv line 2", "SnowOnGround is empty but NOT NULL")

    def test_pass_up_without_a_neighborhood_is_an_error(self):
        self.write_passups([[1, "Full Bus Pass-Up", "2023-09-01", "08:20:00", "08:00:00", "-97.14", "49.89", "11", "Polo Park", ""]])
        self.assertError("PassUp-2023-09.csv line 2", "NeighborhoodName is empty but NOT NULL")

    def test_many_errors_are_grouped_with_sample_lines(self):
        rows = [["11", "Polo Park", "10001", "2023-09-01", "08:00:00", "08:15:00", str(i) + ".5"] for i in range(20)]
        self.write_performance(rows)
        message = self.assertError("Performance-2023-09.csv", "Deviation is not an integer")
        self.assertIn("in 20 rows", message)
        self.assertIn("lines 2, 3, 4, 5, 6, ...", message)

    # ------------------------------------------------------- keys

    def test_exact_duplicate_rows_are_allowed_and_noted(self):
        row = ["11", "Polo Park", "10001", "2023-09-01", "08:00:00", "08:15:00", "-30"]
        self.write_performance([row, row, row])
        errors, notes = self.validate()
        self.assertEqual(errors, [])
        self.assertEqual(
            notes,
            ["2 row(s) repeat an earlier row exactly and will be dropped by the "
             "database (Performance-2023-09.csv 2)"],
        )

    def test_repeated_primary_key_with_other_values_is_an_error(self):
        self.write_passups([
            [1, "Full Bus Pass-Up", "2023-09-01", "08:20:00", "08:00:00", "-97.14", "49.89", "11", "Polo Park", "Downtown"],
            [1, "Wheelchair User Pass-Up", "2023-09-01", "08:20:00", "08:00:00", "-97.14", "49.89", "11", "Polo Park", "Downtown"],
        ])
        self.assertError("PassUp-2023-09.csv line 3", "repeats a primary key (PassUpID)")

    def test_exact_duplicate_row_is_not_a_unique_violation(self):
        write_csv(self.db_dir / "Neighborhood.csv", ["Name", "NeighborhoodID", "Polygon"],
                  [["Downtown", 1, "P"], ["Downtown", 1, "P"], ["Wolseley", 2, "P"]])
        self.assertEqual(self.validate()[0], [])

    def test_rows_differing_only_in_deviation_are_distinct(self):
        self.assertEqual(self.validate()[0], [])  # the fixture has two such rows

    def test_duplicate_passup_id_across_shards_of_this_year(self):
        self.write_passups([[1, "Full Bus Pass-Up", "2023-10-01", "08:20:00", "08:00:00", "-97.14", "49.89", "11", "Polo Park", "Downtown"]], "2023-10")
        self.assertError("PassUp-2023-10.csv", "repeats a primary key (PassUpID)")

    def test_duplicate_passup_id_in_another_years_shard(self):
        write_csv(self.db_dir / "TimeAndWeather-2022-09.csv", WEATHER_HEADER, [["2022-09-01", "08:00:00", "", "", "", ""]])
        self.write_passups([[5, "Full Bus Pass-Up", "2022-09-01", "08:20:00", "08:00:00", "-97.14", "49.89", "11", "Polo Park", "Downtown"]], "2022-09")
        self.assertError("PassUp-2023-11.csv", "repeats a primary key (PassUpID)")

    def test_repeated_route_destination_is_an_exact_duplicate_note(self):
        # BusRoute is all key: a repeated pair is an exact duplicate, which the
        # database drops on load, so it is noted rather than an error.
        write_csv(self.db_dir / "BusRoute.csv", ["RouteNumber", "RouteDestination"], [
            ["11", "Polo Park"], ["11", "Polo Park"], ["BLUE", "Downtown"],
        ])
        errors, notes = self.validate()
        self.assertEqual(errors, [])
        self.assertTrue(any("BusRoute.csv" in note for note in notes))

    def test_unique_neighborhood_id(self):
        write_csv(self.db_dir / "Neighborhood.csv", ["Name", "NeighborhoodID", "Polygon"],
                  [["Downtown", 1, "P"], ["Wolseley", 1, "P"]])
        self.assertError("Neighborhood.csv", "repeats a UNIQUE (NeighborhoodID)")

    def test_empty_primary_key(self):
        write_csv(self.db_dir / "Neighborhood.csv", ["Name", "NeighborhoodID", "Polygon"],
                  [["Downtown", 1, "P"], ["Wolseley", 2, "P"], ["", 3, "P"]])
        self.assertError("Neighborhood.csv", "Name is empty but NOT NULL")

    # ------------------------------------------------------- foreign keys

    def test_performance_stop_not_in_bus_stop(self):
        self.write_performance([["11", "Polo Park", "99999", "2023-09-01", "08:00:00", "08:15:00", "1"]])
        message = self.assertError("Performance-2023-09.csv", "(StopNumber) not in BusStop")
        self.assertIn("99999", message)

    def test_performance_route_stop_not_in_stopped_at(self):
        self.write_performance([["BLUE", "Downtown", "01002", "2023-09-01", "08:00:00", "08:15:00", "1"]])
        self.assertError("Performance-2023-09.csv", "(RouteNumber, RouteDestination, StopNumber) not in StoppedAt")

    def test_performance_hour_not_in_time_and_weather(self):
        self.write_performance([["11", "Polo Park", "10001", "2023-09-01", "10:00:00", "10:15:00", "1"]])
        self.assertError("Performance-2023-09.csv", "(Date, Time) not in TimeAndWeather")

    def test_unresolved_passup_label_fails_with_route_and_label(self):
        self.write_passups([[1, "Full Bus Pass-Up", "2023-09-01", "08:20:00", "08:00:00", "-97.14", "49.89", "24", "To Downtown", "Downtown"]])
        message = self.assertError("PassUp-2023-09.csv", "(RouteNumber, RouteDestination) not in BusRoute")
        self.assertIn("24/To Downtown", message)

    def test_bus_stop_neighborhood_not_in_neighborhood(self):
        write_csv(self.db_dir / "BusStop.csv", ["StopNumber", "StopName", "Latitude", "Longitude", "NeighborhoodName"], [
            ["10001", "Northbound Main at Broadway", "49.89", "-97.14", "Downtown"],
            ["01002", "Westbound Portage at Arlington", "49.88", "-97.17", "Atlantis"],
        ])
        self.assertError("BusStop.csv", "(NeighborhoodName) not in Neighborhood")

    def test_stopped_at_references_bus_route_and_stop(self):
        write_csv(self.db_dir / "StoppedAt.csv", ["RouteNumber", "RouteDestination", "StopNumber"], [
            ["11", "Polo Park", "10001"], ["11", "Polo Park", "01002"], ["BLUE", "Downtown", "10001"], ["12", "Nowhere", "10001"],
        ])
        self.assertError("StoppedAt.csv", "(RouteNumber, RouteDestination) not in BusRoute")

    def test_leading_zero_stop_numbers_match_as_text(self):
        self.assertEqual(self.validate()[0], [])  # 01002 is referenced as text

    # ------------------------------------------------------- checks

    def test_weather_time_must_be_on_the_hour(self):
        write_csv(self.db_dir / "TimeAndWeather-2023-09.csv", WEATHER_HEADER,
                  [["2023-09-01", "08:00:00", "", "", "", ""], ["2023-09-01", "09:00:00", "", "", "", ""], ["2023-09-01", "09:30:00", "", "", "", ""]])
        self.assertError("TimeAndWeather-2023-09.csv", "not an hourly time point")

    def test_performance_time_must_be_hour_of_scheduled_time(self):
        self.write_performance([["11", "Polo Park", "10001", "2023-09-01", "08:00:00", "09:15:00", "1"]])
        self.assertError("Performance-2023-09.csv", "Time is not the hour of ScheduledTime")

    def test_passup_time_must_be_hour_of_passup_time(self):
        self.write_passups([[1, "Full Bus Pass-Up", "2023-09-01", "09:20:00", "08:00:00", "-97.14", "49.89", "11", "Polo Park", "Downtown"]])
        self.assertError("PassUp-2023-09.csv", "Time is not the hour of PassUpTime")

    def test_passup_route_needs_a_destination(self):
        self.write_passups([[1, "Full Bus Pass-Up", "2023-09-01", "08:20:00", "08:00:00", "-97.14", "49.89", "11", "", "Downtown"]])
        self.assertError("PassUp-2023-09.csv", "RouteDestination is empty but NOT NULL")

    def test_coordinates_out_of_range(self):
        write_csv(self.db_dir / "BusStop.csv", ["StopNumber", "StopName", "Latitude", "Longitude", "NeighborhoodName"], [
            ["10001", "Northbound Main at Broadway", "91.0", "-97.14", "Downtown"],
            ["01002", "Westbound Portage at Arlington", "49.88", "-180.5", "Wolseley"],
        ])
        self.assertError("BusStop.csv", "Latitude is outside +/-90")
        self.assertError("BusStop.csv", "Longitude is outside +/-180")

    # ------------------------------------------------------- participation

    def test_participation_in_stopped_at_is_partial(self):
        write_csv(self.db_dir / "BusStop.csv", ["StopNumber", "StopName", "Latitude", "Longitude", "NeighborhoodName"], [
            ["10001", "Northbound Main at Broadway", "49.89", "-97.14", "Downtown"],
            ["01002", "Westbound Portage at Arlington", "49.88", "-97.17", "Wolseley"],
            ["10003", "Unused stop", "49.88", "-97.17", "Wolseley"],
        ])
        write_csv(self.db_dir / "BusRoute.csv", ["RouteNumber", "RouteDestination"], [
            ["11", "Polo Park"], ["BLUE", "Downtown"], ["12", "Unused"],
        ])
        self.assertEqual(self.validate(), ([], []))

    # ------------------------------------------------------- CLI

    def test_main_reports_success_in_one_line(self):
        output = io.StringIO()
        with (
            mock.patch.object(validator, "validate_db_data", return_value=([], [], {"BusStop": 2})),
            redirect_stdout(output),
        ):
            result = validator.main(["2023"])
        self.assertEqual(result, 0)
        text = output.getvalue().strip()
        self.assertEqual(len(text.splitlines()), 1)
        self.assertIn("Database CSV Validator Success: academic year 2023-2024 passed", text)
        self.assertIn("BusStop 2", text)

    def test_main_reports_failure_in_one_line(self):
        output = io.StringIO()
        with (
            mock.patch.object(validator, "validate_db_data", return_value=(["a: bad", "b: worse"], ["note"], {})),
            redirect_stdout(output),
        ):
            result = validator.main(["2023"])
        self.assertEqual(result, 1)
        text = output.getvalue().strip()
        self.assertEqual(len(text.splitlines()), 1)
        self.assertIn("Database CSV Validator Failure: academic year 2023-2024: a: bad; b: worse.", text)
        self.assertIn("Notes: note.", text)


if __name__ == "__main__":
    import unittest

    unittest.main()
