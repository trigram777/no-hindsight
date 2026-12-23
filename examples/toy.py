"""A toy task: guess each day's move from what the morning shows. Everything in it is random.

A morning reading carries a little of the day's move, so there is something real to find.
"""

from __future__ import annotations

import datetime as dt
import random
from pathlib import Path

EDGE = 0.3  # how much of the reading shows up in the move, whose own noise is 1
SESSIONS = 500
SEED = 0

TASK = '''\
"""Each session is scored by the position taken times the day's move."""

KNOWN = ("reading",)


def score(decision, row):
    return max(-1.0, min(1.0, decision)) * row["move"]
'''

BRIEF = """\
Each session, choose a position from -1 to 1 before the day's `move` is known. The score is the
position times the move, so the aim is the highest mean score. `reading` is taken that morning and
may say something about the move to come.
"""


def world(seed: int = SEED) -> list[dict]:
    draw = random.Random(seed)
    day, rows = dt.date(2025, 1, 6), []
    while len(rows) < SESSIONS:
        if day.weekday() < 5:
            reading = round(draw.gauss(0, 1), 8)  # fine enough that none recurs
            move = round(EDGE * reading + draw.gauss(0, 1), 4)
            rows.append({"date": day.isoformat(), "reading": reading, "move": move})
        day += dt.timedelta(days=1)
    return rows


def write(folder: Path, rows: list[dict]) -> Path:
    folder.mkdir(parents=True)
    (folder / "task.py").write_text(TASK)
    (folder / "brief.md").write_text(BRIEF)
    table = [",".join(rows[0]), *(",".join(map(str, row.values())) for row in rows)]
    (folder / "data.csv").write_text("\n".join(table) + "\n")
    return folder
