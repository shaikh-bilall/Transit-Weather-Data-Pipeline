"""Tests for retrying rejected downloads."""

import http.client
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from unittest import TestCase, mock

import support  # noqa: F401  (puts the package on sys.path)
from utils import downloads, weather_download


def http_error(code, reason="Unavailable"):
    return urllib.error.HTTPError("https://example.com/file", code, reason, {}, None)


class TestWithRetries(TestCase):
    def setUp(self):
        patcher = mock.patch.object(downloads, "wait_before_retry")
        self.wait = patcher.start()
        self.addCleanup(patcher.stop)

    def test_succeeds_after_rejections_and_pauses_between_attempts(self):
        request = mock.Mock(
            side_effect=[http_error(503), urllib.error.URLError("reset"), ConnectionResetError(), "done"]
        )
        self.assertEqual(downloads.with_retries(request), "done")
        self.assertEqual(request.call_count, 4)
        self.assertEqual([call.args[0] for call in self.wait.call_args_list], [2, 4, 8])

    def test_gives_up_after_five_attempts_with_the_last_error(self):
        request = mock.Mock(side_effect=http_error(503))
        with self.assertRaisesRegex(RuntimeError, r"HTTP 503 .*gave up after 5 attempts"):
            downloads.with_retries(request, subject="downloading x.zip")
        self.assertEqual(request.call_count, downloads.MAX_ATTEMPTS)
        self.assertEqual(self.wait.call_count, downloads.MAX_ATTEMPTS - 1)

    def test_network_failures_are_retried_too(self):
        request = mock.Mock(side_effect=http.client.IncompleteRead(b"half"))
        with self.assertRaisesRegex(RuntimeError, "Network failure: .*gave up after 5 attempts"):
            downloads.with_retries(request)
        self.assertEqual(request.call_count, 5)

    def test_not_found_is_not_retried(self):
        request = mock.Mock(side_effect=http_error(404, "Not Found"))
        with self.assertRaisesRegex(RuntimeError, "^Dataset missing$"):
            downloads.with_retries(request, not_found_message="Dataset missing")
        request.assert_called_once()
        self.wait.assert_not_called()

    def test_other_errors_are_not_retried(self):
        request = mock.Mock(side_effect=ValueError("bad filename"))
        with self.assertRaises(ValueError):
            downloads.with_retries(request)
        request.assert_called_once()


class TestDownloadsRetry(TestCase):
    def setUp(self):
        patcher = mock.patch.object(downloads, "wait_before_retry")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_download_completes_after_a_rejection(self):
        attempts = []

        def flaky(url, destination):
            attempts.append(destination)
            if len(attempts) == 1:
                Path(destination).write_bytes(b"half")
                raise urllib.error.URLError("reset")
            Path(destination).write_bytes(b"whole")

        with tempfile.TemporaryDirectory() as tmpdir:
            destination = Path(tmpdir) / "a.zip"
            with mock.patch.object(urllib.request, "urlretrieve", side_effect=flaky):
                downloads.download_file("https://example.com/a.zip", destination)
            self.assertEqual(destination.read_bytes(), b"whole")
            self.assertEqual([p.name for p in Path(tmpdir).iterdir()], ["a.zip"])
        self.assertEqual(len(attempts), 2)

    def test_failed_download_leaves_no_file_under_any_name(self):
        def fail_halfway(url, destination):
            Path(destination).write_bytes(b"half")
            raise urllib.error.URLError("reset")

        with tempfile.TemporaryDirectory() as tmpdir:
            destination = Path(tmpdir) / "a.zip"
            with (
                mock.patch.object(urllib.request, "urlretrieve", side_effect=fail_halfway),
                self.assertRaisesRegex(RuntimeError, "gave up after 5 attempts"),
            ):
                downloads.download_file("https://example.com/a.zip", destination)
            self.assertEqual(list(Path(tmpdir).iterdir()), [])

    def test_weather_csv_completes_after_a_rejection(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.headers = {"Content-Disposition": 'attachment; filename="x_2023_P1D.csv"'}
        response.read.return_value = b"data"
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(
                urllib.request, "urlopen", side_effect=[http_error(503), response]
            ) as urlopen:
                path, status = weather_download.download_csv(
                    "https://example.com", tmpdir, r"x_\d{4}_P1D\.csv", "daily"
                )
            self.assertEqual((path.name, status), ("x_2023_P1D.csv", "downloaded"))
            self.assertEqual(path.read_bytes(), b"data")
        self.assertEqual(urlopen.call_count, 2)


if __name__ == "__main__":
    import unittest

    unittest.main()
