"""Tests for the Pass-up neighborhood merger."""

import geopandas
import tempfile
from pathlib import Path
from unittest import TestCase, mock

import pandas as pd

from support import load_script

passup_neighborhood_merger = load_script("merger/passup-neighborhood-merger.py")


class TestPassupNeighborhoodMerger(TestCase):
    def test_output_uses_neighborhood_name_header(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            neighborhoods_csv = root / "Neighborhoods.csv"
            neighborhoods_csv.write_text(
                "Name,Location\n"
                'Central,"POLYGON ((-97.2 49.8, -97.0 49.8, '
                "-97.0 50.0, -97.2 50.0, -97.2 49.8))\"\n",
                encoding="utf-8",
            )
            input_path = root / "PassUp-Sep-2023.csv"
            input_path.write_text(
                "Pass-Up ID,Date,Time,Route Number,Route Destination,"
                "Longitude,Latitude\n"
                "one,09/19/2023,07:14:00 AM,15,Downtown,-97.1,49.9\n",
                encoding="utf-8",
            )
            output_path = root / "PassUp-Sep-2023-by-Neighborhood.csv"
            joined = pd.DataFrame(
                {
                    "Pass-Up ID": ["one"],
                    "Date": ["09/19/2023"],
                    "Time": ["07:14:00 AM"],
                    "Route Number": [15],
                    "Route Destination": ["Downtown"],
                    "Longitude": [-97.1],
                    "Latitude": [49.9],
                    "Name": ["Central"],
                    "index_right": [0],
                    "geometry": [None],
                }
            )

            with (
                mock.patch.object(
                    passup_neighborhood_merger,
                    "NEIGHBORHOODS_CSV",
                    neighborhoods_csv,
                ),
                mock.patch.object(
                    geopandas,
                    "sjoin",
                    return_value=joined,
                ),
            ):
                result, _ = passup_neighborhood_merger.match_neighborhoods(
                    input_path, output_path
                )

            self.assertIn("Neighborhood Name", result.columns)
            self.assertNotIn("neighborhood", result.columns)
            output = pd.read_csv(output_path)
            self.assertEqual(output.loc[0, "Date"], "09/19/2023")
            self.assertEqual(output.loc[0, "Time"], "07:14:00 AM")
            self.assertIn("Neighborhood Name", output.columns)
            self.assertEqual(output.loc[0, "Neighborhood Name"], "Central")


if __name__ == "__main__":
    import unittest

    unittest.main()