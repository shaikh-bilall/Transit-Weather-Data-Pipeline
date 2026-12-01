"""The shape of a database table, as read from schema.sql."""

from __future__ import annotations

from dataclasses import dataclass

from contract.rules import DATABASE_OWNED_COLUMNS, DATABASE_OWNED_TABLES, SHARDED_TABLES


@dataclass(frozen=True)
class Column:
    name: str
    declared_type: str
    kind: str
    max_length: int | None
    not_null: bool  # NOT NULL, or part of the primary key
    primary_key: bool


@dataclass(frozen=True)
class ForeignKey:
    columns: tuple[str, ...]
    table: str
    referenced_columns: tuple[str, ...]


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]
    primary_key: tuple[str, ...]
    unique: tuple[tuple[str, ...], ...]
    foreign_keys: tuple[ForeignKey, ...]
    has_check_constraints: bool = False

    @property
    def csv_columns(self) -> tuple[str, ...]:
        owned = DATABASE_OWNED_COLUMNS.get(self.name, ())
        return tuple(c.name for c in self.columns if c.name not in owned)

    def column(self, name: str) -> Column:
        for column in self.columns:
            if column.name == name:
                return column
        raise KeyError(f"{self.name} has no column {name!r}.")

    @property
    def sharded(self) -> bool:
        return self.name in SHARDED_TABLES


def pipeline_tables(tables: dict[str, Table]) -> dict[str, Table]:
    return {name: t for name, t in tables.items() if name not in DATABASE_OWNED_TABLES}


def parents_first(tables: dict[str, Table], names) -> list[str]:
    """Order ``names`` so each table comes after the tables among them that it references."""
    names = list(names)
    ordered = []
    visiting = set()

    def visit(name):
        if name in ordered:
            return
        if name in visiting:
            raise ValueError(f"The foreign keys of schema.sql form a cycle through {name}.")
        visiting.add(name)
        for fk in tables[name].foreign_keys:
            if fk.table in names and fk.table != name:
                visit(fk.table)
        visiting.discard(name)
        ordered.append(name)

    for name in names:
        visit(name)
    return ordered


def check_mapping(table: Table, columns) -> None:
    """Fail when a writer's columns are no longer exactly the table's CSV columns."""
    expected = list(table.csv_columns)
    if sorted(columns) != sorted(expected):
        raise ValueError(
            f"The {table.name} writer produces {sorted(columns)}, but schema.sql "
            f"declares {expected}. Update the writer for the new schema."
        )
