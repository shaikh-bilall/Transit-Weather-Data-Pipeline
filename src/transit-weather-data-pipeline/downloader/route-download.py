"""Stage and process Winnipeg Transit's GTFS routes data."""

import csv
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import ROUTES_DIRS, STATIC_DIRS, report_failure, report_success

ROUTES_FILENAME = "routes.txt"
OUTPUT_FILENAME = "Routes.csv"
ROUTE_COLUMNS_TO_DROP = {"route_url"}
ROUTE_COLUMN_RENAME_MAP = {
    "route_id": "Route ID",
    "agency_id": "Agency ID",
    "route_short_name": "Route Short Name",
    "route_long_name": "Route Long Name",
    "route_desc": "Route Description",
    "route_type": "Route Type",
    "route_color": "Route Color",
    "route_text_color": "Route Text Color",
    "route_sort_order": "Route Sort Order",
    "continuous_pickup": "Continuous Pickup",
    "continuous_drop_off": "Continuous Drop Off",
    "network_id": "Network ID",
}


def move_routes_to_staging(
    static_dir=STATIC_DIRS["staging"], staging_dir=ROUTES_DIRS["staging"]
):
    """Move the extracted routes.txt file into the routes staging directory."""
    static_dir = Path(static_dir)
    staging_dir = Path(staging_dir)
    destination = staging_dir / ROUTES_FILENAME

    source = None
    if static_dir.is_dir():
        source = next(
            (path for path in static_dir.rglob(ROUTES_FILENAME) if path.is_file()),
            None,
        )
    if source is None:
        if destination.is_file():
            return destination, "skipped"
        raise FileNotFoundError(f"No {ROUTES_FILENAME} file found in {static_dir}.")

    staging_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(destination))
    return destination, "moved"


def convert_routes_to_csv(routes_path, processed_dir=ROUTES_DIRS["processed"]):
    """Convert staged routes.txt to Routes.csv with readable column names."""
    routes_path = Path(routes_path)
    processed_dir = Path(processed_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)
    destination = processed_dir / OUTPUT_FILENAME

    with routes_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError(f"No header row found in {routes_path}.")

        column_names = {
            field: ROUTE_COLUMN_RENAME_MAP.get(
                field, field.replace("_", " ").title()
            )
            for field in reader.fieldnames
            if field not in ROUTE_COLUMNS_TO_DROP
        }
        fieldnames = list(column_names.values())
        with destination.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(
                {
                    output_name: row[source_name]
                    for source_name, output_name in column_names.items()
                }
                for row in reader
            )

    return destination, "converted"


def main():
    """Stage and convert Winnipeg Transit routes data."""
    try:
        routes_path, move_status = move_routes_to_staging()
        if move_status == "skipped":
            message = f"{routes_path.name} is already available."
        else:
            message = f"{routes_path.name} was moved to staging successfully."
        report_success("Routes Downloader", message)

        csv_path, _ = convert_routes_to_csv(routes_path)
        report_success(
            "Routes Downloader",
            f"{csv_path.name} was converted successfully.",
        )
    except (OSError, RuntimeError, ValueError) as error:
        report_failure("Routes Downloader", error)
        sys.exit(1)


if __name__ == "__main__":
    main()