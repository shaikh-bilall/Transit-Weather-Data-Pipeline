"""Tests for the data/db/ contract module (schema reading, formats, CSV output)."""

import tempfile
from pathlib import Path
from unittest import TestCase

from db_support import SCHEMA_SQL

import db_contract  # contract/db-contract.py, registered by db_support


class TestSchemaReading(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = db_contract.load_schema(SCHEMA_SQL)

    def test_pipeline_writes_every_table_but_category_lookup(self):
        self.assertEqual(
            sorted(db_contract.pipeline_tables(self.tables)),
            sorted(["TimeAndWeather", "Neighborhood", "BusStop", "BusRoute",
                    "StoppedAt", "Performance", "PassUp"]),
        )

    def test_category_is_not_a_csv_column(self):
        table = self.tables["TimeAndWeather"]
        self.assertIn("Category", [c.name for c in table.columns])
        self.assertNotIn("Category", table.csv_columns)

    def test_csv_columns_follow_schema_order(self):
        self.assertEqual(
            self.tables["Performance"].csv_columns,
            ("RouteNumber", "RouteDestination", "StopNumber", "Date", "Time",
             "ScheduledTime", "Deviation"),
        )

    def test_primary_keys_are_not_null_even_where_sqlite_allows_null(self):
        passup_id = self.tables["PassUp"].column("PassUpID")
        self.assertTrue(passup_id.primary_key)
        self.assertTrue(passup_id.not_null)
        self.assertTrue(self.tables["Neighborhood"].column("Name").not_null)

    def test_types_and_lengths(self):
        stop = self.tables["BusStop"]
        self.assertEqual((stop.column("StopNumber").kind, stop.column("StopNumber").max_length), ("VARCHAR", 10))
        self.assertEqual(stop.column("Latitude").kind, "FLOAT")
        self.assertEqual(self.tables["Neighborhood"].column("Polygon").kind, "TEXT")
        self.assertFalse(self.tables["PassUp"].column("NeighborhoodName").not_null)

    def test_unique_and_foreign_keys(self):
        self.assertEqual(self.tables["Neighborhood"].unique, (("NeighborhoodID",),))
        fks = {(fk.columns, fk.table) for fk in self.tables["Performance"].foreign_keys}
        self.assertIn((("RouteNumber", "RouteDestination", "StopNumber"), "StoppedAt"), fks)
        self.assertIn((("Date", "Time"), "TimeAndWeather"), fks)

    def test_sharded_tables(self):
        self.assertTrue(self.tables["Performance"].sharded)
        self.assertFalse(self.tables["BusStop"].sharded)


class TestSchemaErrors(TestCase):
    def test_missing_schema_file(self):
        with self.assertRaises(FileNotFoundError):
            db_contract.load_schema(Path("does-not-exist.sql"))

    def test_undefined_type_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "schema.sql"
            path.write_text("CREATE TABLE T (A BLOB);", encoding="utf-8")
            with self.assertRaises(ValueError):
                db_contract.load_schema(path)


def column(kind, max_length=None, not_null=False):
    return db_contract.Column("C", kind, kind, max_length, not_null, False)


class TestValueFormats(TestCase):
    def test_empty_is_null(self):
        self.assertIsNone(db_contract.value_error(column("FLOAT"), ""))
        self.assertIsNotNone(db_contract.value_error(column("FLOAT", not_null=True), ""))

    def test_dates(self):
        self.assertIsNone(db_contract.value_error(column("DATE"), "2024-02-29"))
        for bad in ("2023-02-29", "09/01/2023", "2023-9-01", "2023-09-01 "):
            with self.subTest(bad=bad):
                self.assertIsNotNone(db_contract.value_error(column("DATE"), bad))

    def test_times(self):
        for good in ("00:00:00", "23:59:59"):
            self.assertIsNone(db_contract.value_error(column("TIME"), good))
        for bad in ("24:00:00", "7:00:00", "07:00", "07:60:00", "07:34:55 AM"):
            with self.subTest(bad=bad):
                self.assertIsNotNone(db_contract.value_error(column("TIME"), bad))

    def test_integers(self):
        for good in ("0", "-42", "3754446"):
            self.assertIsNone(db_contract.value_error(column("INTEGER"), good))
        for bad in ("1.0", "+3", " 3", "x"):
            with self.subTest(bad=bad):
                self.assertIsNotNone(db_contract.value_error(column("INTEGER"), bad))

    def test_floats(self):
        for good in ("-97.1459288410626", "0", "22.8"):
            self.assertIsNone(db_contract.value_error(column("FLOAT"), good))
        for bad in ("nan", "inf", "1e-05", "abc", ".5"):
            with self.subTest(bad=bad):
                self.assertIsNotNone(db_contract.value_error(column("FLOAT"), bad))

    def test_varchar_length_and_whitespace(self):
        self.assertIsNone(db_contract.value_error(column("VARCHAR", 5), "12345"))
        self.assertIsNotNone(db_contract.value_error(column("VARCHAR", 5), "123456"))
        self.assertIsNotNone(db_contract.value_error(column("VARCHAR", 20), " Downtown"))
        self.assertIsNotNone(db_contract.value_error(column("VARCHAR", 20), "Downtown "))

    def test_text_is_unbounded(self):
        self.assertIsNone(db_contract.value_error(column("TEXT"), "x" * 100_000))

    def test_hourly_and_hour_of(self):
        self.assertTrue(db_contract.is_hourly("08:00:00"))
        self.assertFalse(db_contract.is_hourly("08:00:01"))
        self.assertEqual(db_contract.hour_of("06:31:20"), "06:00:00")


class TestNormalizers(TestCase):
    def test_normalize_float(self):
        self.assertEqual(db_contract.normalize_float(""), "")
        self.assertEqual(db_contract.normalize_float("22.8"), "22.8")
        self.assertEqual(db_contract.normalize_float("1e-05"), "0.00001")
        self.assertEqual(db_contract.normalize_float("+3"), "3")
        for bad in ("nan", "inf", "x"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                db_contract.normalize_float(bad)

    def test_as_float_field_leaves_non_numbers_for_the_validator(self):
        self.assertEqual(db_contract.as_float_field("M"), "M")

    def test_normalize_time(self):
        self.assertEqual(db_contract.normalize_time("07:00"), "07:00:00")
        self.assertEqual(db_contract.normalize_time("07:00:05"), "07:00:05")
        with self.assertRaises(ValueError):
            db_contract.normalize_time("7 PM")


class TestFiles(TestCase):
    def test_shard_names(self):
        self.assertEqual(db_contract.shard_filename("PassUp", 2023, 9), "PassUp-2023-09.csv")
        self.assertEqual(db_contract.parse_shard_filename("PassUp-2023-09.csv"), ("PassUp", 2023, 9))
        for bad in ("PassUp-2023-13.csv", "PassUp-2023-9.csv", "PassUp.csv", "PassUp-2023-09.txt"):
            with self.subTest(bad=bad):
                self.assertIsNone(db_contract.parse_shard_filename(bad))

    def test_written_csv_has_no_bom_lf_endings_and_rfc4180_quoting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "db" / "BusStop.csv"
            count = db_contract.write_table_csv(
                path, ["A", "B"], [["Portage & Main, North", 'Say "hi"'], ["x", ""]]
            )
            data = path.read_bytes()
            self.assertEqual(count, 2)
            self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r", data)
            self.assertEqual(
                data.decode("utf-8"),
                'A,B\n"Portage & Main, North","Say ""hi"""\nx,\n',
            )
            self.assertEqual(list(Path(directory, "db").iterdir()), [path])

    def test_failed_write_leaves_no_partial_file(self):
        def rows():
            yield ["1", "2"]
            raise ValueError("source broke")

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "T.csv"
            with self.assertRaises(ValueError):
                db_contract.write_table_csv(path, ["A", "B"], rows())
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_mapping_must_match_schema(self):
        table = db_contract.Table(
            "T",
            (column("TEXT"),),
            (),
            (),
            (),
        )
        db_contract.check_mapping(table, ["C"])
        with self.assertRaises(ValueError):
            db_contract.check_mapping(table, ["C", "D"])
