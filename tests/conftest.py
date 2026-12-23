import pytest
import toy

from nohindsight import Script, Task, prepare, run_agent

ROWS = toy.world()[:40]
CUTOFF, TRAINED_TO = ROWS[20]["date"], ROWS[29]["date"]


@pytest.fixture
def task(tmp_path):
    return Task.load(toy.write(tmp_path / "task", ROWS))


@pytest.fixture
def ready(task, tmp_path):
    """Prepare a run of the toy task: 20 sessions to train on, 10 it may remember, 10 clean."""

    def make(**controls):
        dates = {"cutoff": CUTOFF, "trained_to": TRAINED_TO}
        return prepare(task, tmp_path / "run", **(dates | controls))

    return make


@pytest.fixture
def play(task, tmp_path):
    """Run an agent given as source code, and return its result."""

    def go(source, **controls):
        script = tmp_path / "agent.py"
        script.write_text(source)
        dates = {"cutoff": CUTOFF, "trained_to": TRAINED_TO}
        return run_agent(task, Script(script), tmp_path / "run", **(dates | controls))

    return go
