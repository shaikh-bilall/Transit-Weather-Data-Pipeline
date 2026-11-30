"""Command-line arguments shared by the pipeline scripts."""

import argparse
from datetime import date
from pathlib import Path

from utils.months import parse_month
from utils.paths import DB_SCHEMA_SQL

ACADEMIC_YEAR_HELP = "Starting year of the academic year (e.g., 2023 for Sep 2023-Apr 2024)"
FIRST_RECORDED_YEAR = 1840


def academic_year_parser(description, flag=False):
    parser = argparse.ArgumentParser(description=description)
    name = "--year" if flag else "year"
    options = {"required": True} if flag else {}
    parser.add_argument(name, type=int, help=ACADEMIC_YEAR_HELP, **options)
    return parser


def calendar_month_parser(description, schema=False):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--year", type=int, required=True, help="Calendar year")
    parser.add_argument(
        "--month", type=int, choices=range(1, 13), required=True, help="Calendar month"
    )
    if schema:
        add_schema_argument(parser)
    return parser


def add_schema_argument(parser):
    parser.add_argument(
        "--schema",
        type=Path,
        default=DB_SCHEMA_SQL,
        help="schema.sql to write against (default: contract/schema.sql)",
    )


def add_month_name_argument(parser, required):
    parser.add_argument(
        "--month",
        type=str,
        required=required,
        help="Month of the data (1-12 or name like Jan, January)",
    )


def resolve_month_name(parser, parsed):
    """Set ``parsed.month_num`` from ``parsed.month``, or exit with a usage error."""
    parsed.month_num = None
    if parsed.month is None:
        return parsed
    try:
        parsed.month_num = parse_month(parsed.month)
    except ValueError as error:
        parser.error(str(error))
    return parsed


def check_recorded_year(parser, year, latest=None, label="Year"):
    latest = date.today().year if latest is None else latest
    if not FIRST_RECORDED_YEAR <= year <= latest:
        parser.error(f"{label} must be between {FIRST_RECORDED_YEAR} and {latest}, got {year}.")
