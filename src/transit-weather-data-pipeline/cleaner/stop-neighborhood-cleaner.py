import pandas as pd
import sys
from pathlib import Path

INPUT_PATH = r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Neighborhood\Stops-by-Neighborhood.csv"
OUTPUT_PATH = r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Neighborhood\Stops-by-Neighborhood-Cleaned.csv"

try:
    # Read the CSV file
    df = pd.read_csv(INPUT_PATH)

    # Keep only the specified columns
    df = df[["Stop Number", "Neighborhood"]]

    # Save the result to a new CSV file
    df.to_csv(OUTPUT_PATH, index=False)

    print(f"{'─' * 50}")
    print(f"Stop Neighborhood Cleaner")
    print(f"{'─' * 50}")
    print(f"  Input:   Stops-by-Neighborhood.csv")
    print(f"  Output:  Stops-by-Neighborhood-Cleaned.csv")
    print(f"  Rows:    {len(df)}")
    print(f"  Columns: {len(df.columns)}")
    print(f"  Status:  Completed")

except FileNotFoundError:
    print(f"{'─' * 50}")
    print(f"Stop Neighborhood Cleaner")
    print(f"{'─' * 50}")
    print(f"  Error:   Input file not found: {Path(INPUT_PATH).name}")
    print(f"{'─' * 50}")
    sys.exit(1)
except KeyError as e:
    print(f"{'─' * 50}")
    print(f"Stop Neighborhood Cleaner")
    print(f"{'─' * 50}")
    print(f"  Error:   Missing expected column: {e}")
    print(f"{'─' * 50}")
    sys.exit(1)