# Transit & Weather Data Pipeline

This project helps you download and validate Winnipeg transit and weather data. It covers monthly transit on-time performance, hourly weather observations and daily snow-on-ground data, and transit pass-up information associated with neighborhoods. You can run the workflow for one or more academic years.

## Usage

You need Python 3. To download data, you also need an internet connection.

From the project directory, start the interactive menu:

```bash
python src/main.py
```

Choose an option from the menu:

- `d` — download data
- `v` — validate data
- `h` — show help
- `q` — quit

For downloads or validation, enter the requested year range in `yyyy-yyyy` format. Each year is the starting year of an academic year that runs from September through the following April, and both endpoints are included. For example, `2022-2024` selects the academic years starting in 2022, 2023, and 2024.

Downloaded, processed datasets are available under `data/processed/`.