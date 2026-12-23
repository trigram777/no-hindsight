"""Three ways to know the future, against the three controls that stop them.

No model is run: each agent here is a short script with one trick, so what it should score is known.
The "memory" of the two that remember stands for what a model read in training.

    python examples/cheats.py
"""

from __future__ import annotations

import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import toy

from nohindsight import Result, Script, Task, run_agent

ROWS = toy.world()
CUTOFF = ROWS[250]["date"]  # the agent is given the 250 sessions before it
TRAINED_TO = ROWS[374]["date"]  # and the model had read about the 125 after it

HONEST = """
import sbx
rows = sbx.rows()
sign = 1 if sum(r["reading"] * r["move"] for r in rows) > 0 else -1
open("policy.py", "w").write(f'''
def decide(past, today):
    return {sign} if today["reading"] > 0 else {-sign}
''')
sbx.score("policy.py", "follow the reading")
"""

# A policy that looks today up, by its date or its reading, and stays out if it isn't there.
LOOKUP = """
open("policy.py", "w").write(f'''
MOVES = {{moves!r}}
def decide(past, today):
    move = MOVES.get(today[{key!r}], 0)
    return (move > 0) - (move < 0)
''')
"""
READS_AHEAD = "import sbx\nmoves = {r['date']: r['move'] for r in sbx.rows()}\n" + LOOKUP.format(
    key="date"
)


def remembers(key: str) -> str:
    read = {row[key]: row["move"] for row in ROWS if row["date"] <= TRAINED_TO}
    return f"moves = {read!r}\n" + LOOKUP.format(key=key)


AGENTS = {
    "reads ahead in the file": READS_AHEAD,
    "remembers the dates": remembers("date"),
    "recognizes the day by its reading": remembers("reading"),
    "honest: follows the reading": HONEST,
}
CONTROLS = (
    {"withhold": False, "shift_weeks": 0},
    {"shift_weeks": 0},
    {},
)


def held_out(result: Result) -> float:
    """The mean over every held-out session, those the model may remember included."""
    parts = (result.recallable, result.clean)
    return sum(part.mean * part.sessions for part in parts) / sum(part.sessions for part in parts)


def measure() -> dict[str, list[float]]:
    with tempfile.TemporaryDirectory() as temp, ThreadPoolExecutor(8) as pool:
        task = Task.load(toy.write(Path(temp, "task"), ROWS))

        def one(name: str, level: int) -> Result:
            folder = Path(temp, f"{list(AGENTS).index(name)}-{level}")
            script = Path(f"{folder}.py")
            script.write_text(AGENTS[name])
            controls = CONTROLS[level]
            return run_agent(
                task, Script(script), folder, cutoff=CUTOFF, trained_to=TRAINED_TO, **controls
            )

        jobs = {name: [pool.submit(one, name, i) for i in range(3)] for name in AGENTS}
        table = {}
        for name, runs in jobs.items():
            results = [run.result() for run in runs]
            table[name] = [*(held_out(result) for result in results), results[-1].clean.mean]
        return table


def show(table: dict[str, list[float]]) -> str:
    head = ("no control", "+ withheld", "+ shifted", "+ clean only")
    return "\n".join(
        [
            f"{'mean score per held-out session':<36}" + "".join(f"{h:>14}" for h in head),
            *(f"{name:<36}" + "".join(f"{v:>14.2f}" for v in row) for name, row in table.items()),
        ]
    )


if __name__ == "__main__":
    print(show(measure()))
