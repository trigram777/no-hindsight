"""Reading a task and walking a policy through it. This file runs on both sides of the sandbox."""

from __future__ import annotations

import csv
import importlib.util
import math


def cell(text):
    """A CSV cell: a number if it reads as one, None if it is empty, else the text."""
    if text is None or text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return text


def read_rows(path):
    with open(path, newline="") as file:
        return [
            {k: v if k == "date" else cell(v) for k, v in r.items()} for r in csv.DictReader(file)
        ]


def load(path, name):
    """A module from a file, wherever it lies."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def walk(decide, rows, known, score):
    """Score a policy session by session, oldest first.

    ``decide(past, today)`` is handed every earlier session whole, and of today's only the date
    and the ``known`` columns. The rest of today reaches it after it has answered.
    """
    past, scores = [], []
    for row in rows:
        today = {"date": row["date"], **{k: row[k] for k in known}}
        decision = float(decide(past, today))
        if not math.isfinite(decision):
            raise ValueError(f"the policy decided {decision} for {row['date']}")
        scores.append(float(score(decision, dict(row))))
        past.append(dict(row))
    return scores
