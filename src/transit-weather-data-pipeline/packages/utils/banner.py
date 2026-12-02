"""The menu's header: the pipeline drawn as a pipe with its stages as joints, and what is on disk.

An academic year is ready once data/db/ holds every month's shard of every
monthly table; only data/db/ is needed after that, so the rest of data/ is
reported as space that deleting would free.
"""

import os
from pathlib import Path

from contract.rules import SHARDED_TABLES
from contract.table_files import parse_shard_filename
from utils.months import academic_year_months, academic_year_of
from utils.paths import DATA_DIR, DB_DIRS
from utils.reporting import describe_size
from utils.terminal import BOLD, CYAN, DIM, can_print, paint

TITLE = "Transit & Weather Data Pipeline"
PLACE = "Winnipeg"
STAGES = ("Download", "Clean", "Validate", "Delete")

UNICODE_GLYPHS = {"line": "═", "wall": "║", "top": "╦", "bottom": "╩", "mark": "^", "dot": "·"}
ASCII_GLYPHS = {"line": "=", "wall": "|", "top": "+", "bottom": "+", "mark": "^", "dot": "|"}
PIPE_END = 2
INDENT = " "


def glyphs(stream=None):
    return UNICODE_GLYPHS if can_print("".join(UNICODE_GLYPHS.values()), stream) else ASCII_GLYPHS


def _label(stage, active, stream):
    if not active:
        return paint(stage, BOLD, stream=stream)
    if stage in active:
        return paint(stage, BOLD, CYAN, stream=stream)
    return paint(stage, DIM, stream=stream)


def pipe(active=(), stream=None):
    """The stages as joints of a pipe; the ``active`` ones are marked underneath."""
    g = glyphs(stream)
    cells = [f" {stage} " for stage in STAGES]
    end = g["line"] * PIPE_END

    def rim(joint):
        return INDENT + end + joint + joint.join(g["line"] * len(cell) for cell in cells) + joint + end

    labels = g["wall"].join(f" {_label(stage, active, stream)} " for stage in STAGES)
    lines = [rim(g["top"]), INDENT + " " * PIPE_END + g["wall"] + labels + g["wall"], rim(g["bottom"])]
    if active:
        marks = " ".join(
            f" {(g['mark'] if stage in active else ' ') * len(stage)} " for stage in STAGES
        )
        lines.append((INDENT + " " * (PIPE_END + 1) + marks).rstrip())
    return "\n".join(lines)


def academic_years_in_db(db_dir=DB_DIRS["processed"]):
    """Return (ready years, partly written years), each sorted."""
    db_dir = Path(db_dir)
    shards = set()
    if db_dir.is_dir():
        for path in db_dir.iterdir():
            parsed = parse_shard_filename(path.name)
            if parsed is not None and parsed[0] in SHARDED_TABLES:
                shards.add(parsed)
    years = {academic_year_of(year, month) for _table, year, month in shards}
    ready = {
        year
        for year in years
        if all(
            (table, month_year, month) in shards
            for table in SHARDED_TABLES
            for month_year, month in academic_year_months(year)
        )
    }
    return sorted(ready), sorted(years - ready)


def folder_size(path):
    total = 0
    for root, _dirs, names in os.walk(path, followlinks=False):
        for name in names:
            try:
                total += Path(root, name).lstat().st_size
            except OSError:
                continue
    return total


def unused_size(data_dir=DATA_DIR, kept_dir=DB_DIRS["processed"]):
    data_dir = Path(data_dir)
    if not data_dir.is_dir():
        return 0
    kept = Path(kept_dir).resolve()
    return sum(
        folder_size(entry) if entry.is_dir() else entry.lstat().st_size
        for entry in data_dir.iterdir()
        if entry.resolve() != kept
    )


def _years_text(years):
    return ", ".join(f"{year}-{year + 1}" for year in years)


def status_line(stream=None, data_dir=DATA_DIR, db_dir=DB_DIRS["processed"]):
    ready, partial = academic_years_in_db(db_dir)
    parts = [f"Ready: {_years_text(ready)}" if ready else "Ready: none yet"]
    if partial:
        parts.append(f"Incomplete: {_years_text(partial)}")
    parts.append(f"data/db {describe_size(folder_size(db_dir))}")
    parts.append(f"unused {describe_size(unused_size(data_dir, db_dir))}")
    separator = f" {glyphs(stream)['dot']} "
    return INDENT + separator.join(parts)


def banner(stream=None):
    dot = glyphs(stream)["dot"]
    title = INDENT + paint(TITLE, BOLD, stream=stream) + f" {dot} {PLACE}"
    return "\n".join((title, pipe(stream=stream), status_line(stream)))
