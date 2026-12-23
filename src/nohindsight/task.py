"""What an agent is asked to do, read from a folder."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import dates
from .inside import core

Row = dict[str, Any]


@dataclass(frozen=True)
class Task:
    """A folder with three files.

    ``data.csv``: one row per session, with a ``date`` column (YYYY-MM-DD).
    ``task.py``: ``KNOWN``, the columns known before deciding, and ``score(decision, row)``.
    ``brief.md``: what the agent is to do, in your words.
    """

    folder: Path
    rows: list[Row]
    known: tuple[str, ...]
    score: Callable[[float, Row], float]
    brief: str

    @classmethod
    def load(cls, folder: str | Path) -> Task:
        folder = Path(folder).resolve()
        rows = core.read_rows(folder / "data.csv")
        rule = core.load(folder / "task.py", "nohindsight_task")
        known = tuple(rule.KNOWN)
        if not rows or not dates.is_date(rows[0].get("date") or ""):
            raise ValueError("data.csv needs rows, and a date column of YYYY-MM-DD")
        days = [row["date"] for row in rows]
        if not all(dates.is_date(day) for day in days) or days != sorted(set(days)):
            raise ValueError("data.csv needs one row per date, oldest first")
        missing = set(known) - set(rows[0])
        if missing:
            raise ValueError(f"KNOWN names columns that data.csv lacks: {sorted(missing)}")
        for row in rows:
            if any(isinstance(v, float) and not math.isfinite(v) for v in row.values()):
                raise ValueError(f"data.csv has a number that isn't finite on {row['date']}")
        return cls(folder, rows, known, rule.score, (folder / "brief.md").read_text())

    def shifted(self, weeks: int) -> list[Row]:
        """The rows with every date moved, and every trace of one taken out of the text."""
        if weeks == 0:
            return [dict(row) for row in self.rows]

        def move(value: Any) -> Any:
            if not isinstance(value, str):
                return value
            return dates.shift(value, weeks) if dates.is_date(value) else dates.scrub(value)

        return [{column: move(value) for column, value in row.items()} for row in self.rows]
