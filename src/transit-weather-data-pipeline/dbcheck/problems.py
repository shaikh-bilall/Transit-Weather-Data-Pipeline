"""Problems grouped by file and reason, with a few sample lines and values per group."""

from collections import Counter

SAMPLE_LINES = 5
SAMPLE_VALUES = 10


class _Group:
    def __init__(self):
        self.count = 0
        self.lines = []
        self.values = Counter()


class Problems:
    def __init__(self):
        self._groups = {}

    def add(self, filename, reason, line=None, value=None):
        group = self._groups.setdefault((filename, reason), _Group())
        group.count += 1
        if line is not None and len(group.lines) < SAMPLE_LINES:
            group.lines.append(line)
        if value is not None:
            group.values[value] += 1

    def __bool__(self):
        return bool(self._groups)

    def messages(self):
        return [
            _message(filename, reason, group)
            for (filename, reason), group in self._groups.items()
        ]


def _message(filename, reason, group):
    where = filename
    if group.count == 1 and group.lines:
        where = f"{filename} line {group.lines[0]}"
    return f"{where}: {reason}" + _line_samples(group) + _value_samples(group.values)


def _line_samples(group):
    if group.count <= 1:
        return ""
    text = f" in {group.count} rows"
    if group.lines:
        more = ", ..." if group.count > len(group.lines) else ""
        text += f" (lines {', '.join(map(str, group.lines))}{more})"
    return text


def _value_samples(values):
    if not values:
        return ""
    shown = ", ".join(
        f"{value} x{n}" if n > 1 else str(value) for value, n in values.most_common(SAMPLE_VALUES)
    )
    text = f"; {len(values)} distinct: {shown}"
    extra = len(values) - min(len(values), SAMPLE_VALUES)
    if extra:
        text += f", and {extra} more"
    return text
