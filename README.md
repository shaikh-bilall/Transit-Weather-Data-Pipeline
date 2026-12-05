# Transit & Weather Data Pipeline

This project helps you download and validate Winnipeg transit and weather data. It covers monthly transit on-time performance, hourly weather observations and daily snow-on-ground data, and transit pass-up information associated with neighborhoods. You can run the workflow for one or more academic years.

**Transit data scope:** This project is intended only for Winnipeg Transit data from academic years up to and including 2024. It does not cover data from after Winnipeg Transit’s major overhaul in summer 2025.

## Requirements and setup

Use Python 3.13.7. PyCharm is not required; any IDE or a terminal can be used. To keep the project dependencies separate from other Python projects, create a virtual environment in the project directory and install the dependencies there.

In Windows PowerShell, from the project directory, run:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

This installs the packages listed in `requirements.txt` into this project's `.venv`; it does not install them globally. If you use another operating system, create a virtual environment with its Python 3.13.7 interpreter and install `requirements.txt` with that environment's `python -m pip`.

## Usage

From the project directory, start the interactive menu:

```bash
python src/main.py
```

On Windows, if `python` is not on `PATH`, you can try `py -3.13 src\main.py`. To ensure the project virtual environment is used, run `.venv\Scripts\python.exe src\main.py` instead (or use the equivalent interpreter path for your operating system).

Choose an option from the menu:

- `d` — Download data
- `v` — Validate data
- `delete` — Delete unused data (everything except data/db); type the whole word, then confirm with `yes`
- `h` — Show help
- `q` — Quit

Each step reports a line such as `Download Success: …` (green) or `Download Failure: …` (red). Anything else off the happy path is red too, such as a year range that can't be used or a deletion you declined. Colour is shown only on a terminal, and setting the `NO_COLOR` environment variable turns it off.

For downloads or validation, enter the requested year range in `yyyy-yyyy` format. Each year is the starting year of an academic year that runs from September through the following April. The range includes the first year and excludes the second year; for example, `2023-2024` selects only the academic year starting in 2023, and `2022-2024` selects the academic years starting in 2022 and 2023. It is recommended to validate the downloaded files after all downloads are completed. If a provider rejects a download, check your internet connection and retry. Files already downloaded are skipped if not deleted.

### Deleting unused data

Only `data/db/` is needed once the downloads are complete. To free disk space, type `delete` at the menu: it deletes everything else under `data/`, for every year. That includes the raw downloads in `data/raw/`, the intermediate files in `data/staging/` and the processed files in `data/processed/`. It does not ask for a year range, and it does not check that the data was validated first, but it asks you to confirm with `yes` or `no` before deleting anything. Delete at your own risk: the deleted files cannot be recovered. It is recommended to validate once after the downloads and before deleting. Downloading a year again fetches, stages and processes all of its files, because there are no raw, staging or processed files left to reuse.

## Data and external services

Data files are intentionally not included in the repository. Download the required data using the menu's download option. Downloaded and processed files are written under `data/`, including `data/processed/`. The CSV files for loading data into the database are written to `data/db/`.

Downloads depend on external providers, including Environment Canada, Winnipeg Open Data, Winnipeg Transit GTFS, and the hosted transit archive. Provider outages, unavailable data for a requested period, or changes to a provider's URL or response format can cause a download or processing step to fail, even when your internet connection works. Such provider errors are an expected limitation; check the requested period and try again later if a service is unavailable.

## Tests

After installing the requirements, run the tests from the project directory with:

```powershell
.venv\Scripts\python.exe -m pytest
```