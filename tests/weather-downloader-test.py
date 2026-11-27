"""Tests for the Environment Canada weather downloaders."""

import importlib.util
import io
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock
from urllib.parse import parse_qs, urlsplit

_downloader_dir = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "downloader"
)
sys.path.insert(0, str(_downloader_dir))


def _load_downloader(module_name, filename):
    spec = importlib.util.spec_from_file_location(module_name, _downloader_dir / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


daily_download = _load_downloader("daily_weather_download", "daily-weather-download.py")
hourly_download = _load_downloader("hourly_weather_download", "hourly-weather-download.py")
academic_year_download = _load_downloader(
    "academic_year_weather_download", "academic-year-weather-download.py"
)


class TestDailyParseArgs(TestCase):
    def test_station_id_defaults_to_27174(self):
        args = daily_download.parse_args(["--year", "2023"])

        self.assertEqual(args.year, 2023)
        self.assertEqual(args.station_id, 27174)

    def test_custom_station_id(self):
        args = daily_download.parse_args(["--year", "2023", "--station-id", "12345"])

        self.assertEqual(args.station_id, 12345)

    def test_invalid_year_is_rejected(self):
        with self.assertRaises(SystemExit):
            daily_download.parse_args(["--year", "0"])

    def test_non_numeric_station_id_is_rejected(self):
        with self.assertRaises(SystemExit):
            daily_download.parse_args(["--year", "2023", "--station-id", "station"])


class TestDailyDownloadUrl(TestCase):
    def test_url_requests_selected_year_station_and_daily_timeframe(self):
        url = daily_download.get_download_url(2023, 12345)
        query = parse_qs(urlsplit(url).query)

        self.assertEqual(query["format"], ["csv"])
        self.assertEqual(query["stationID"], ["12345"])
        self.assertEqual(query["Year"], ["2023"])
        self.assertEqual(query["Month"], ["1"])
        self.assertEqual(query["Day"], ["1"])
        self.assertEqual(query["timeframe"], ["2"])


class TestDailyDownloadCsv(TestCase):
    def _response(self, content=b"Longitude (x),Climate ID\n-97.25,502S001\n"):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = content
        response.headers = {
            "Content-Disposition": (
                'attachment; filename="en_climate_daily_MB_502S001_2023_P1D.csv"'
            )
        }
        return response

    def test_saves_csv_using_source_filename(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(
                daily_download.urllib.request, "urlopen", return_value=self._response()
            ):
                destination, status = daily_download.download_csv(
                    "https://example.com/data.csv", Path(tmpdir)
                )

            self.assertEqual(status, "downloaded")
            self.assertEqual(
                destination.name,
                "en_climate_daily_MB_502S001_2023_P1D.csv",
            )
            self.assertEqual(
                destination.read_bytes(),
                b"Longitude (x),Climate ID\n-97.25,502S001\n",
            )

    def test_existing_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            destination = Path(tmpdir) / "en_climate_daily_MB_502S001_2023_P1D.csv"
            destination.write_bytes(b"existing")
            response = self._response()
            with mock.patch.object(
                daily_download.urllib.request, "urlopen", return_value=response
            ):
                result, status = daily_download.download_csv(
                    "https://example.com/data.csv", Path(tmpdir)
                )

            self.assertEqual(result, destination)
            self.assertEqual(status, "skipped")
            self.assertEqual(destination.read_bytes(), b"existing")
            response.read.assert_not_called()

    def test_main_skips_existing_file_without_http_request(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            destination = Path(tmpdir) / "en_climate_daily_MB_502S001_2023_P1D.csv"
            destination.write_bytes(b"existing")
            response = self._response()
            with mock.patch.object(daily_download, "DATA_DIR", Path(tmpdir)):
                with mock.patch.object(
                    daily_download.urllib.request, "urlopen", return_value=response
                ) as urlopen:
                    with redirect_stdout(io.StringIO()):
                        daily_download.main(["--year", "2023"])

            urlopen.assert_not_called()

    def test_http_error_is_reported_without_partial_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            error = daily_download.urllib.error.HTTPError(
                "https://example.com/data.csv", 404, "Not Found", {}, None
            )
            with mock.patch.object(
                daily_download.urllib.request, "urlopen", side_effect=error
            ):
                output = io.StringIO()
                with redirect_stdout(output), self.assertRaises(SystemExit):
                    daily_download.download_csv("https://example.com/data.csv", Path(tmpdir))

            self.assertIn("HTTP 404", output.getvalue())
            self.assertEqual(list(Path(tmpdir).iterdir()), [])

    def test_network_error_during_response_read_leaves_no_file(self):
        response = self._response()
        response.read.side_effect = daily_download.urllib.error.URLError(
            "Connection refused"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(
                daily_download.urllib.request, "urlopen", return_value=response
            ):
                output = io.StringIO()
                with redirect_stdout(output), self.assertRaises(SystemExit):
                    daily_download.download_csv("https://example.com/data.csv", Path(tmpdir))

            self.assertIn("Network failure", output.getvalue())
            self.assertEqual(list(Path(tmpdir).iterdir()), [])


class TestHourlyParseArgs(TestCase):
    def test_station_id_defaults_to_27174(self):
        args = hourly_download.parse_args(["--year", "2023", "--month", "7"])

        self.assertEqual(args.year, 2023)
        self.assertEqual(args.month, 7)
        self.assertEqual(args.station_id, 27174)

    def test_custom_station_id(self):
        args = hourly_download.parse_args(
            ["--year", "2023", "--month", "7", "--station-id", "12345"]
        )

        self.assertEqual(args.station_id, 12345)

    def test_month_out_of_range_is_rejected(self):
        for month in ("0", "13"):
            with self.subTest(month=month), self.assertRaises(SystemExit):
                hourly_download.parse_args(["--year", "2023", "--month", month])

    def test_invalid_year_is_rejected(self):
        with self.assertRaises(SystemExit):
            hourly_download.parse_args(["--year", "0", "--month", "7"])


class TestHourlyDownloadUrl(TestCase):
    def test_url_requests_selected_period_station_and_hourly_timeframe(self):
        url = hourly_download.get_download_url(2023, 7, 12345)
        query = parse_qs(urlsplit(url).query)

        self.assertEqual(query["format"], ["csv"])
        self.assertEqual(query["stationID"], ["12345"])
        self.assertEqual(query["Year"], ["2023"])
        self.assertEqual(query["Month"], ["7"])
        self.assertEqual(query["Day"], ["1"])
        self.assertEqual(query["timeframe"], ["1"])


class TestHourlyDownloadCsv(TestCase):
    def _response(self, content=b"Longitude (x),Climate ID\n-97.25,502S001\n"):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = content
        response.headers = {
            "Content-Disposition": (
                'attachment; filename="en_climate_hourly_MB_502S001_07-2023_P1H.csv"'
            )
        }
        return response

    def test_saves_csv_using_source_filename(self):
        content = b"Longitude (x),Climate ID\n-97.25,502S001\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(
                hourly_download.urllib.request,
                "urlopen",
                return_value=self._response(content),
            ):
                destination, status = hourly_download.download_csv(
                    "https://example.com/data.csv", Path(tmpdir)
                )

            self.assertEqual(status, "downloaded")
            self.assertEqual(
                destination.name,
                "en_climate_hourly_MB_502S001_07-2023_P1H.csv",
            )
            self.assertEqual(destination.read_bytes(), content)

    def test_existing_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            destination = Path(tmpdir) / "en_climate_hourly_MB_502S001_07-2023_P1H.csv"
            destination.write_bytes(b"existing")
            response = self._response()
            with mock.patch.object(
                hourly_download.urllib.request, "urlopen", return_value=response
            ):
                result, status = hourly_download.download_csv(
                    "https://example.com/data.csv", Path(tmpdir)
                )

            self.assertEqual(result, destination)
            self.assertEqual(status, "skipped")
            self.assertEqual(destination.read_bytes(), b"existing")
            response.read.assert_not_called()

    def test_main_skips_existing_file_without_http_request(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            destination = Path(tmpdir) / "en_climate_hourly_MB_502S001_07-2023_P1H.csv"
            destination.write_bytes(b"existing")
            response = self._response()
            with mock.patch.object(hourly_download, "DATA_DIR", Path(tmpdir)):
                with mock.patch.object(
                    hourly_download.urllib.request, "urlopen", return_value=response
                ) as urlopen:
                    with redirect_stdout(io.StringIO()):
                        hourly_download.main(["--year", "2023", "--month", "7"])

            urlopen.assert_not_called()

    def test_http_error_is_reported_without_partial_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            error = hourly_download.urllib.error.HTTPError(
                "https://example.com/data.csv", 503, "Unavailable", {}, None
            )
            with mock.patch.object(
                hourly_download.urllib.request, "urlopen", side_effect=error
            ):
                output = io.StringIO()
                with redirect_stdout(output), self.assertRaises(SystemExit):
                    hourly_download.download_csv(
                        "https://example.com/data.csv", Path(tmpdir)
                    )

            self.assertIn("HTTP 503", output.getvalue())
            self.assertEqual(list(Path(tmpdir).iterdir()), [])

    def test_network_error_during_response_read_leaves_no_file(self):
        response = self._response()
        response.read.side_effect = hourly_download.urllib.error.URLError(
            "Connection refused"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(
                hourly_download.urllib.request, "urlopen", return_value=response
            ):
                output = io.StringIO()
                with redirect_stdout(output), self.assertRaises(SystemExit):
                    hourly_download.download_csv(
                        "https://example.com/data.csv", Path(tmpdir)
                    )

            self.assertIn("Network failure", output.getvalue())
            self.assertEqual(list(Path(tmpdir).iterdir()), [])


class TestAcademicYearParseArgs(TestCase):
    def test_start_year_and_default_station_id(self):
        args = academic_year_download.parse_args(["--year", "2023"])

        self.assertEqual(args.year, 2023)
        self.assertIsNone(args.station_id)

    def test_custom_station_id(self):
        args = academic_year_download.parse_args(
            ["--year", "2023", "--station-id", "12345"]
        )

        self.assertEqual(args.station_id, 12345)

    def test_missing_year_is_rejected(self):
        with self.assertRaises(SystemExit):
            academic_year_download.parse_args(["--station-id", "12345"])

    def test_positional_year_is_rejected(self):
        with self.assertRaises(SystemExit):
            academic_year_download.parse_args(["2023"])

    def test_invalid_start_year_is_rejected(self):
        with self.assertRaises(SystemExit):
            academic_year_download.parse_args(["--year", "9999"])

    def test_non_positive_station_id_is_rejected(self):
        with self.assertRaises(SystemExit):
            academic_year_download.parse_args(
                ["--year", "2023", "--station-id", "0"]
            )


class TestAcademicYearSchedule(TestCase):
    def test_months_run_from_september_through_april(self):
        self.assertEqual(
            academic_year_download.get_academic_year_months(2023),
            [
                (2023, 9),
                (2023, 10),
                (2023, 11),
                (2023, 12),
                (2024, 1),
                (2024, 2),
                (2024, 3),
                (2024, 4),
            ],
        )

    def test_main_runs_two_daily_and_eight_hourly_downloads(self):
        with mock.patch.object(
            academic_year_download.subprocess,
            "run",
            return_value=mock.Mock(returncode=0),
        ) as run:
            academic_year_download.main(["--year", "2023"])

        daily_script = str(_downloader_dir / "daily-weather-download.py")
        hourly_script = str(_downloader_dir / "hourly-weather-download.py")
        expected_commands = [
            [sys.executable, daily_script, "--year", "2023"],
            [sys.executable, daily_script, "--year", "2024"],
        ]
        expected_commands.extend(
            [sys.executable, hourly_script, "--year", str(year), "--month", str(month)]
            for year, month in academic_year_download.get_academic_year_months(2023)
        )

        self.assertEqual([call.args[0] for call in run.call_args_list], expected_commands)

    def test_station_id_is_forwarded_to_every_child_run(self):
        with mock.patch.object(
            academic_year_download.subprocess,
            "run",
            return_value=mock.Mock(returncode=0),
        ) as run:
            academic_year_download.main(
                ["--year", "2023", "--station-id", "12345"]
            )

        self.assertEqual(run.call_count, 10)
        for call in run.call_args_list:
            self.assertEqual(call.args[0][-2:], ["--station-id", "12345"])

    def test_failures_are_reported_and_later_runs_continue(self):
        return_codes = [0, 1, 0, 0, 0, 0, 1, 0, 0, 0]
        with mock.patch.object(
            academic_year_download.subprocess,
            "run",
            side_effect=[mock.Mock(returncode=code) for code in return_codes],
        ) as run:
            output = io.StringIO()
            with redirect_stdout(output), self.assertRaises(SystemExit) as error:
                academic_year_download.main(["--year", "2023"])

        self.assertEqual(error.exception.code, 1)
        self.assertEqual(run.call_count, 10)
        self.assertIn("8/10 downloads completed", output.getvalue())
        self.assertIn("Failed:  2 download(s)", output.getvalue())
        self.assertIn("Daily 2024", output.getvalue())
        self.assertIn("Hourly Jan-2024", output.getvalue())


if __name__ == "__main__":
    import unittest

    unittest.main()