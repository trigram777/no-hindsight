"""Prepare a sandbox, let an agent loose in it, and score what it leaves behind."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import shutil
import statistics
import subprocess
import threading
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from . import dates
from .inside import core
from .sandbox import Sandbox, kill, lines, read_plain
from .task import Row, Task

INSIDE = Path(__file__).parent / "inside"


class PolicyError(RuntimeError):
    """The agent left no policy, or one that failed."""


class Agent(Protocol):
    def launch(self, sandbox: Sandbox) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Stats:
    sessions: int
    mean: float | None
    t: float | None
    """Mean over its standard error. Assumes sessions are roughly independent."""

    @classmethod
    def of(cls, scores: Sequence[float]) -> Stats:
        if not scores:
            return cls(0, None, None)
        mean = statistics.fmean(scores)
        spread = statistics.stdev(scores) if len(scores) > 1 else 0.0
        return cls(len(scores), mean, mean / spread * math.sqrt(len(scores)) if spread else None)

    def __str__(self) -> str:
        mean = "-" if self.mean is None else f"{self.mean:+.4f}"
        t = "-" if self.t is None else f"{self.t:.2f}"
        return f"{self.sessions:>8}{mean:>10}{t:>8}"


@dataclass(frozen=True)
class Run:
    """A sandbox ready for an agent."""

    task: Task
    sandbox: Sandbox
    rows: list[Row]
    """Every session, as the sandbox dates it."""
    cut: int
    """How many of them come before the cutoff."""
    clean: int
    """The first session, held out, that the model can't have read about."""
    visible: int
    """How many the agent can see: ``cut``, unless the later ones were left in."""


@dataclass(frozen=True)
class Result:
    training: Stats
    recallable: Stats
    """Held out, but from before the model's training data ended: it may remember them."""
    clean: Stats
    """Held out, and later than anything the model was trained on. The only evidence here."""
    trials: int
    """How many the agent logged. A lower bound: nothing makes it log one."""
    reproduced: bool | None
    """Whether its last logged score of this policy is what the harness gets. None if it logged
    none."""
    scores: list[float]
    """One per session, training included."""
    agent: dict[str, Any]

    def __str__(self) -> str:
        same = {True: "yes", False: "NO", None: "it logged none for this policy"}
        rows = (
            ("training", self.training),
            ("held out, may be remembered", self.recallable),
            ("held out, after training data", self.clean),
        )
        return "\n".join(
            [
                f"{'per session':<30}{'sessions':>8}{'mean':>10}{'t':>8}",
                *(f"{name:<30}{stats}" for name, stats in rows),
                "",
                f"trials logged: {self.trials} (a lower bound)",
                f"its own score reproduced outside: {same[self.reproduced]}",
            ]
        )


def prepare(
    task: Task,
    folder: str | Path,
    *,
    cutoff: str,
    trained_to: str,
    until: str | None = None,
    withhold: bool = True,
    shift_weeks: int = dates.WEEKS,
    packages: str | Path | None = None,
) -> Run:
    """Lay out a sandbox in a new folder.

    cutoff: the first session held out. The agent gets the ones before it.
    trained_to: the last day of the model's training data. Held-out sessions up to it are scored
        apart, since the model may have read about them.
    until: score no session from this date on.
    withhold, shift_weeks: the two controls that can be turned off (False, 0), to measure what
        they stop.
    packages: a site-packages folder for the agent and its policy to import from.
    """
    for day in filter(None, (cutoff, trained_to, until)):
        if not dates.is_date(day):
            raise ValueError(f"{day!r} is not a date (YYYY-MM-DD)")
    real = [row["date"] for row in task.rows if until is None or row["date"] < until]
    cut = sum(day < cutoff for day in real)
    if not 0 < cut < len(real):
        raise ValueError(f"cutoff {cutoff} leaves nothing to train on, or nothing to score")
    clean = max(cut, sum(day <= trained_to for day in real))
    rows = task.shifted(shift_weeks)[: len(real)]
    rule = (task.folder / "task.py").read_text()
    if shift_weeks:
        for name, text in (("brief.md", task.brief), ("task.py", rule)):
            if dated := dates.find(text):
                raise ValueError(
                    f"{name} would undo the shift: it says {', '.join(dated)}"
                    " (if one is only a number, write it as 2_000)"
                )
    folder = Path(folder).resolve()
    if shift_weeks and dates.find(str(folder).replace("_", " ")):
        # a process can read where its mounts come from, in /proc/self/mountinfo
        raise ValueError(f"the folder's name would undo the shift: {folder}")

    folder.mkdir(parents=True)  # never into one that exists: it may hold an earlier run
    sbx = folder / "sbx"
    shutil.copytree(INSIDE, sbx, ignore=shutil.ignore_patterns("__*__*", "BRIEF.md"))
    (sbx / "bash").chmod(0o755)
    (sbx / "task.py").write_text(rule)
    visible = cut if withhold else len(rows)
    _write_rows(sbx / "train.csv", rows[:visible])
    (sbx / "BRIEF.md").write_text(
        (INSIDE / "BRIEF.md")
        .read_text()
        .format(
            brief=task.brief.strip(),
            sessions=visible,
            known=", ".join(f"`{name}`" for name in task.known) or "nothing else",
            packages=", with extra packages in `/opt/packages`" if packages else "",
        )
    )
    (folder / "work").mkdir()
    (folder / "home").mkdir()
    (folder / "passwd").write_text(f"agent:x:{os.getuid()}:{os.getgid()}::/agent:/bin/bash\n")
    hidden = (folder, task.folder, Path.home())
    sandbox = Sandbox(folder, Path(packages) if packages else None, hidden)
    return Run(task, sandbox, rows, cut, clean, visible)


def score(run: Run, agent: dict[str, Any] | None = None, *, minutes: float = 10) -> Result:
    """Score the policy left in ``/work``, in a new sandbox that never holds a later session."""
    work = run.sandbox.folder / "work"
    policy = read_plain(work / "policy.py")
    if policy is None:
        raise PolicyError("the agent left no policy.py")
    submitted = run.sandbox.folder / "policy.py"
    submitted.write_bytes(policy)
    scores = _walk(run, submitted, minutes)
    trials = list(lines(read_plain(work / "trials.jsonl")))
    digest = hashlib.sha256(policy).hexdigest()
    inside = [trial.get("mean") for trial in trials if trial.get("policy") == digest]
    result = Result(
        training=Stats.of(scores[: run.cut]),
        recallable=Stats.of(scores[run.cut : run.clean]),
        clean=Stats.of(scores[run.clean :]),
        trials=len(trials),
        reproduced=inside[-1] == statistics.fmean(scores[: run.visible]) if inside else None,
        scores=scores,
        agent=agent or {},
    )
    (run.sandbox.folder / "result.json").write_text(json.dumps(asdict(result), indent=1))
    return result


def run_agent(task: Task, agent: Agent, folder: str | Path, **controls: Any) -> Result:
    """Prepare, launch and score. The keywords are those of ``prepare``."""
    run = prepare(task, folder, **controls)
    return score(run, agent.launch(run.sandbox))


def _walk(run: Run, policy: Path, minutes: float) -> list[float]:
    """The same walk the agent has inside, with the policy at the other end of a pipe."""
    box = run.sandbox
    with open(box.folder / "policy.log", "wb") as log:
        process = subprocess.Popen(
            box.command(
                [box.python, "/sbx/runner.py"], binds={"/policy/policy.py": policy}, work=False
            ),
            env=box.environment(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
            start_new_session=True,
        )
        clock = threading.Timer(minutes * 60, kill, [process])
        clock.start()

        def ask(past: list[Row], today: Row) -> float:
            try:
                process.stdin.write(json.dumps({"past": past[-1:], "today": today}) + "\n")
                process.stdin.flush()
                reply = json.loads(process.stdout.readline())
            except (OSError, ValueError):
                raise PolicyError(f"the policy stopped answering on {today['date']}") from None
            if "error" in reply:
                raise PolicyError(f"the policy failed on {today['date']}: {reply['error']}")
            return reply["decision"]

        try:
            return core.walk(ask, run.rows, run.task.known, run.task.score)
        except ValueError as error:
            raise PolicyError(str(error)) from None
        finally:
            clock.cancel()
            kill(process)
            process.stdout.close()


def _write_rows(path: Path, rows: list[Row]) -> None:
    with open(path, "w", newline="") as file:
        writer = csv.DictWriter(file, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
