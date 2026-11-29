"""Tests for matching stops produced by the stops downloader."""

import importlib.util
import tempfile
from pathlib import Path
from unittest import TestCase, mock

import pandas as pd

_project_root = Path(__file__).resolve().parent.parent
_downloader_file = (
    _project_root
    / "src"
    / "transit-weather-data-pipeline"
    / "downloader"
    / "stops-download.py"
)
_neighborhood_file = (
    _project_root
    / "src"
    / "transit-weather-data-pipeline"
    / "cleaner"
    / "stop-neighborhood-merger.py"
)


def _load_module(module_name, file_path):
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stops_download = _load_module("stops_download_for_neighborhood_test", _downloader_file)
stop_neighborhood = _load_module(
    "stop_neighborhood_for_test", _neighborhood_file
)


class TestStopNeighborhood(TestCase):
    def test_header_only_downloader_output_writes_empty_result(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            stops_txt = root / "stops.txt"
            processed_dir = root / "processed" / "stops"
            staging_dir = root / "staging" / "stops"
            neighborhoods_csv = root / "Neighborhoods.csv"
            output_csv = processed_dir / "Stops-With-Neighborhoods.csv"

            stops_txt.write_text(
                "stop_id,stop_name,stop_lat,stop_lon\n", encoding="utf-8"
            )
            stops_download.convert_stops_to_csv(stops_txt, staging_dir)
            neighborhoods_csv.write_text("Name,Location\n", encoding="utf-8")

            with (
                mock.patch.object(
                    stop_neighborhood,
                    "BIG_CSV",
                    staging_dir / "Stops.csv",
                ),
                mock.patch.object(
                    stop_neighborhood, "NEIGHBORHOODS_CSV", neighborhoods_csv
                ),
                mock.patch.object(stop_neighborhood, "OUTPUT_CSV", output_csv),
            ):
                stop_neighborhood.main()

            output = pd.read_csv(output_csv)

        self.assertEqual(len(output), 0)
        self.assertEqual(
            list(output.columns),
            [
                "Stop Number",
                "Stop Name",
                "Neighborhood Name",
                "Longitude",
                "Latitude",
            ],
        )

    def test_writes_downloader_output_to_staging_stops(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            stops_txt = root / "stops.txt"
            processed_dir = root / "processed" / "stops"
            staging_dir = root / "staging" / "stops"
            neighborhoods_csv = root / "Neighborhoods.csv"
            stops_csv = staging_dir / "Stops.csv"
            output_csv = processed_dir / "Stops-With-Neighborhoods.csv"

            stops_download.convert_stops_to_csv(
                self._write_stops(stops_txt), staging_dir
            )
            neighborhoods_csv.write_text(
                "Name,Location\n"
                'Central,"POLYGON ((-97.2 49.8, -97.0 49.8, '
                '-97.0 50.0, -97.2 50.0, -97.2 49.8))"\n'
                'Downtown,"POLYGON ((-97.2 49.8, -97.0 49.8, '
                '-97.0 50.0, -97.2 50.0, -97.2 49.8))"\n',
                encoding="utf-8",
            )

            with (
                mock.patch.object(stop_neighborhood, "BIG_CSV", stops_csv),
                mock.patch.object(
                    stop_neighborhood, "NEIGHBORHOODS_CSV", neighborhoods_csv
                ),
                mock.patch.object(stop_neighborhood, "OUTPUT_CSV", output_csv),
            ):
                stop_neighborhood.main()

            output = pd.read_csv(output_csv, dtype={"Stop Number": str})
            self.assertTrue(stops_csv.is_file())
            self.assertFalse((processed_dir / "Stops.csv").exists())

        self.assertEqual(output_csv.name, "Stops-With-Neighborhoods.csv")
        self.assertEqual(output_csv.parent.name, "stops")
        self.assertEqual(
            stop_neighborhood.BIG_CSV,
            stop_neighborhood.STOPS_DIRS["staging"] / "Stops.csv",
        )
        self.assertEqual(
            stop_neighborhood.OUTPUT_CSV,
            stop_neighborhood.STOPS_DIRS["processed"]
            / "Stops-With-Neighborhoods.csv",
        )
        self.assertEqual(
            list(output.columns),
            [
                "Stop Number",
                "Stop Name",
                "Neighborhood Name",
                "Longitude",
                "Latitude",
            ],
        )
        self.assertEqual(output["Stop Number"].tolist(), ["00100", "200", "300"])
        self.assertEqual(
            output["Stop Name"].tolist(),
            ["Inside", "Outside", "Invalid coordinates"],
        )
        self.assertEqual(output.loc[0, "Neighborhood Name"], "Central")
        self.assertTrue(pd.isna(output.loc[1, "Neighborhood Name"]))
        self.assertTrue(pd.isna(output.loc[2, "Neighborhood Name"]))
        self.assertEqual(output.loc[0, "Longitude"], -97.1)
        self.assertEqual(output.loc[0, "Latitude"], 49.9)
        self.assertTrue(pd.isna(output.loc[2, "Longitude"]))
        self.assertTrue(pd.isna(output.loc[2, "Latitude"]))

    @staticmethod
    def _write_stops(path):
        path.write_text(
            "stop_id,stop_name,stop_lat,stop_lon\n"
            "00100,Inside,49.9,-97.1\n"
            "200,Outside,49.9,-98.0\n"
            "300,Invalid coordinates,not-a-latitude,not-a-longitude\n",
            encoding="utf-8",
        )
        return path


if __name__ == "__main__":
    import unittest

    unittest.main()