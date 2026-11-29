"""Clean the staged Winnipeg Transit routes CSV."""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import ROUTES_DIRS, report_failure, report_success

OUTPUT_FILENAME = "Routes.csv"
ROUTES_CSV_TO_CLEAN = ROUTES_DIRS["staging"] / OUTPUT_FILENAME
OUTPUT_DIR = ROUTES_DIRS["processed"]
ROUTE_COLUMNS_TO_DROP = {
    "Route Short Name",
    "Route Color",
    "Route Text Color",
    "Route Sort Order",
}


def clean_routes(input_csv=ROUTES_CSV_TO_CLEAN, output_dir=OUTPUT_DIR):
    """Write Routes.csv without display-only route columns."""
    input_csv = Path(input_csv)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / OUTPUT_FILENAME

    with input_csv.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError(f"No header row found in {input_csv}.")

        fieldnames = [
            field for field in reader.fieldnames if field not in ROUTE_COLUMNS_TO_DROP
        ]
        with destination.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(reader)

    return destination, "cleaned"


def main():
    """Clean staged routes into the processed routes directory."""
    try:
        csv_path, _ = clean_routes()
    except (OSError, RuntimeError, ValueError, csv.Error) as error:
        report_failure("Routes Cleaner", error)
        sys.exit(1)

    report_success(
        "Routes Cleaner",
        f"{csv_path.name} was cleaned successfully.",
    )


if __name__ == "__main__":
    main()