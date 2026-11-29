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

- `d` — download data
- `v` — validate data
- `h` — show help
- `q` — quit

For downloads or validation, enter the requested year range in `yyyy-yyyy` format. Each year is the starting year of an academic year that runs from September through the following April. The range includes the first year and excludes the second year; for example, `2023-2024` selects only the academic year starting in 2023, and `2022-2024` selects the academic years starting in 2022 and 2023.

## Data

Data files are intentionally not included in the repository. Download the required data first using the menu's download option. Downloaded and processed files are written under `data/`, including `data/processed/`.

## Database tables (`data/db/`)

The last download step writes one CSV per database table under `data/db/`, for [Transit-Weather-DB-Interface](../Transit-Weather-DB-Interface) to load. The tables' shape is set by that project's `src/main/resources/schema.sql`, which is the interface between the two projects. This pipeline reads it (it must be checked out next to this project) and never keeps its own copy. If the schema changes, the writers stop with a message naming the table instead of writing the old shape.

| File | Table | Source |
|---|---|---|
| `Neighborhood.csv` | Neighborhood | `processed/neighborhood/Neighborhoods.csv` |
| `BusStop.csv` | BusStop | `processed/stops/Stops-With-Neighborhoods.csv` (GTFS archive 2025-04-13, the last before the June 2025 network change) |
| `BusRoute.csv`, `StoppedAt.csv` | BusRoute, StoppedAt | every month of transit written so far; RouteName from `processed/routes/Routes.csv` |
| `TimeAndWeather-YYYY-MM.csv` | TimeAndWeather | `processed/weather/Hourly-Weather-<Mon>-<YYYY>-With-Snow.csv` |
| `Performance-YYYY-MM.csv` | Performance | `processed/transit/Transit-<Month>-<YYYY>.csv` |
| `PassUp-YYYY-MM.csv` | PassUp | `processed/passup/PassUp-<Mon>-<YYYY>-Route-Resolved.csv` |

The contract:

- Files are UTF-8 with no byte-order mark, comma-separated with RFC 4180 quoting, and `\n` line endings.
- The header is the table's columns from `schema.sql`. `TimeAndWeather.Category` is left out because a database trigger sets it, and there is no `CategoryLookUp.csv` because the database owns that table.
- An empty field is NULL. Dates are `YYYY-MM-DD`, times are 24-hour `HH:MM:SS`, and hourly time points are `HH:00:00`.
- Academic years are added one at a time. Each year writes its own monthly shards and extends `BusRoute.csv` and `StoppedAt.csv` without removing earlier years' rows. Re-running a year is harmless.
- Every transit row is written to Performance. Source rows that differ only in Row ID become identical rows; the database project drops those when it loads them, and the validator only counts them in a note. Rows that differ only in Deviation are distinct and all kept.

**Pass-up routes.** Pass-ups name destinations the way bus signs do ("To Downtown"), while BusRoute uses trip destinations ("Downtown"). `cleaner/passup-route-normalizer.py` resolves each label to one destination of the **same route number**. It tries an exact match after text normalization first, then whole-word containment, then the nearest stop the route serves. Whatever is left is looked up in the reviewed mapping [`mappings/passup-route-destinations.csv`](src/transit-weather-data-pipeline/mappings/passup-route-destinations.csv), where every entry needs a justification. A label is never replaced with an empty value. An unresolved label keeps its original text and is reported with its route and count, and validation fails until the mapping covers it. The resolved file keeps the original label, the rule used and the nearest stop, for traceability.

**Validation.** `validator/db-csv-validator.py` checks every point of the contract for the requested academic years:

- file names, shard placement and stray files
- encoding and headers
- types, formats, lengths and NULLs
- primary keys and UNIQUE columns across shards
- every foreign key against the other `data/db/` files
- hourly time points, the PassUp route both-or-neither rule and coordinate ranges

Problems are reported as file, line(s) and reason. Routes and stops take part in StoppedAt partially: a stop or route with no StoppedAt row is allowed.

## External services

Downloads depend on external providers, including Environment Canada, Winnipeg Open Data, Winnipeg Transit GTFS, and the hosted transit archive. Provider outages, unavailable data for a requested period, or changes to a provider's URL or response format can cause a download or processing step to fail, even when your internet connection works. Such provider errors are an expected limitation; check the requested period and try again later if a service is unavailable.

## Tests

After installing the requirements, run the tests from the project directory with:

```powershell
.venv\Scripts\python.exe -m pytest
```