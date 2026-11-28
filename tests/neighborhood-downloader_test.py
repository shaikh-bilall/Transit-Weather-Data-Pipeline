"""Tests for the neighborhood downloader without requiring network access."""

import importlib.util
import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

_downloader_file = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "transit-weather-data-pipeline"
    / "downloader"
    / "neighborhood-download.py"
)
_spec = importlib.util.spec_from_file_location(
    "neighborhood_download",
    _downloader_file,
)
neighborhood_download = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(neighborhood_download)


class TestDownloadData(TestCase):
    def test_default_directory_is_processed_neighborhood(self):
        processed_dir = neighborhood_download.NEIGHBORHOOD_DIRS["processed"]

        self.assertEqual(
            neighborhood_download.download_data.__defaults__[0], processed_dir
        )
        self.assertEqual(processed_dir.parts[-2:], ("processed", "neighborhood"))

    def test_downloads_csv_to_neighborhood_directory_with_expected_name(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            processed_dir = Path(tmpdir) / "processed" / "neighborhood"

            def save_csv(url, destination):
                Path(destination).write_text("Name,Location\nCentral,polygon\n")

            with mock.patch.object(
                neighborhood_download.urllib.request,
                "urlretrieve",
                side_effect=save_csv,
            ) as retrieve:
                path, status = neighborhood_download.download_data(processed_dir)

            self.assertEqual(path, processed_dir / "Neighborhoods.csv")
            self.assertEqual(path.read_text(), "Name,Location\nCentral,polygon\n")

        self.assertEqual(status, "downloaded")
        retrieve.assert_called_once_with(
            neighborhood_download.DOWNLOAD_URL,
            str(path),
        )

    def test_download_url_uses_winnipeg_dataset_export(self):
        self.assertEqual(
            neighborhood_download.DOWNLOAD_URL,
            "https://data.winnipeg.ca/api/v3/views/8k6x-xxsy/export.csv",
        )

    def test_existing_file_skips_download(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            processed_dir = Path(tmpdir) / "processed" / "neighborhood"
            processed_dir.mkdir(parents=True)
            existing_file = processed_dir / "Neighborhoods.csv"
            existing_file.write_text("existing data")

            with mock.patch.object(
                neighborhood_download.urllib.request, "urlretrieve"
            ) as retrieve:
                path, status = neighborhood_download.download_data(processed_dir)

        self.assertEqual(path, existing_file)
        self.assertEqual(status, "skipped")
        retrieve.assert_not_called()

    def test_main_prints_one_success_line_when_file_is_available(self):
        output = io.StringIO()
        with (
            mock.patch.object(
                neighborhood_download,
                "download_data",
                return_value=(Path("Neighborhoods.csv"), "skipped"),
            ),
            redirect_stdout(output),
        ):
            neighborhood_download.main()

        self.assertEqual(
            output.getvalue(),
            "Neighborhood Downloader Success: "
            "Neighborhoods.csv is already available.\n",
        )


if __name__ == "__main__":
    import unittest

    unittest.main()