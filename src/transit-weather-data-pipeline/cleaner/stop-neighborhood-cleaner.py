import pandas as pd

# Read the CSV file
df = pd.read_csv(r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Neighborhood\Stops-by-Neighborhood.csv")

# Keep only the specified columns
df = df[["Stop Number", "Neighborhood"]]

# Save the result to a new CSV file
df.to_csv(r"C:\Users\bilal\OneDrive\Documents\G-Drive Off-Sync\3380-Project Datasets\Raw Dataset\Neighborhood\Stops-by-Neighborhood-Cleaned.csv", index=False)

print("Done! Saved filtered data to Stops-by-Neighborhood-Cleaned.csv")