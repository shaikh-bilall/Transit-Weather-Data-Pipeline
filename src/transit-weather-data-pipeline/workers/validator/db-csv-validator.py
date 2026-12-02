#!/usr/bin/env python3
"""Validate data/db/ against schema.sql for an academic year.

Checks the single-file tables and the year's monthly shards: file layout,
encoding, headers, values, keys (across every shard of a table), foreign keys
against the other data/db/ files, and the contract's extra rules.
"""

import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from contract.schema import load_schema, open_schema_database
from contract.tables import pipeline_tables
from dbcheck.file_layout import classify_files, validation_targets
from dbcheck.file_validation import validate_file
from dbcheck.keys import collect_references, other_shard_keys
from dbcheck.problems import Problems
from utils.cli import academic_year_parser
from utils.csv_checks import allow_long_fields
from utils.months import academic_year_label, academic_year_months
from utils.paths import DB_DIRS, DB_SCHEMA_SQL
from utils.reporting import report_validation

OPERATION = "Database CSV Validator"
DB_DIR = DB_DIRS["processed"]

allow_long_fields()


def parse_args(args=None):
    parser = academic_year_parser(
        "Validate data/db/ against schema.sql for an academic year (Sep-Apr)."
    )
    parser.add_argument("--schema", type=Path, default=DB_SCHEMA_SQL)
    return parser.parse_args(args)


def validate_db_data(year, db_dir=DB_DIR, schema_path=DB_SCHEMA_SQL):
    """Return the problems found, as one message per problem."""
    db_dir = Path(db_dir)
    try:
        tables = pipeline_tables(load_schema(schema_path))
    except (OSError, ValueError) as error:
        return [f"Could not read schema.sql: {error}"]
    if not db_dir.is_dir():
        return [f"Required directory does not exist: {db_dir}"]

    problems = Problems()
    singles, shards = classify_files(db_dir, tables, problems)
    targets = validation_targets(tables, singles, shards, academic_year_months(year), problems)
    with closing(open_schema_database(schema_path)) as schema_db:
        schema_db.isolation_level = None
        _validate_targets(tables, targets, singles, shards, problems, schema_db)
    return problems.messages()


def _validate_targets(tables, targets, singles, shards, problems, schema_db):
    references = collect_references(tables, singles, shards)
    target_paths = {path for _table, path, _period in targets}
    shared = {
        table.name: other_shard_keys(table, target_paths, singles, shards)
        for table in tables.values()
    }
    for table, path, period in targets:
        validate_file(path, table, references, problems, period, shared[table.name], schema_db)


def main(args=None):
    config = parse_args(args)
    errors = validate_db_data(config.year, schema_path=config.schema)
    return report_validation(OPERATION, academic_year_label(config.year), errors)


if __name__ == "__main__":
    raise SystemExit(main())
