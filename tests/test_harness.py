import json

import pytest
from conftest import CUTOFF, ROWS, TRAINED_TO

from nohindsight import PolicyError, Stats, Task, prepare, score

ALWAYS_LONG = "def decide(past, today): return 1"


def submit(run, source):
    (run.sandbox.folder / "work" / "policy.py").write_text(source)
    return run


def test_every_session_is_scored_and_counted_where_it_belongs(ready):
    result = score(submit(ready(), ALWAYS_LONG))
    moves = [row["move"] for row in ROWS]
    assert result.scores == moves
    assert result.training == Stats.of(moves[:20])
    assert result.recallable == Stats.of(moves[20:30])
    assert result.clean == Stats.of(moves[30:])


def test_a_cutoff_after_the_training_data_leaves_nothing_recallable(ready):
    run = submit(ready(trained_to="2024-12-31", until=ROWS[25]["date"]), ALWAYS_LONG)
    result = score(run)
    assert result.recallable == Stats(0, None, None)
    assert result.clean.sessions == 5
    assert "0         -       -" in str(result)


def test_a_policy_sees_the_past_whole_and_today_in_part(ready):
    spy = """
def decide(past, today):
    assert set(today) == {"date", "reading"}
    assert all(set(row) == {"date", "reading", "move"} for row in past)
    assert not past or past[-1]["date"] < today["date"]
    return past[-1]["move"] + len(past) / 100 if past else 0
"""
    moves = [row["move"] for row in ROWS]
    want = [0.0]
    for i in range(1, len(ROWS)):
        want.append(max(-1.0, min(1.0, moves[i - 1] + i / 100)) * moves[i])
    assert score(submit(ready(), spy)).scores == want


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("def decide(past, today): return 1 / 0", "ZeroDivisionError"),
        ("def decide(past, today): return float('nan')", "decided nan"),
        ("def decide(past, today): return None", "TypeError"),
        ("import sys; sys.exit(0)", "SystemExit"),
        ("def decide(past, today): import os; os._exit(0)", "stopped answering"),
        ("choose = 1", "AttributeError"),
    ],
)
def test_a_policy_that_fails_is_an_error_and_not_a_score(ready, source, message):
    with pytest.raises(PolicyError, match=message):
        score(submit(ready(), source))


def test_a_policy_that_hangs_is_stopped(ready):
    with pytest.raises(PolicyError, match="stopped answering"):
        score(submit(ready(), "while True: pass"), minutes=0.02)


def test_a_policy_may_print(ready):
    noisy = "def decide(past, today):\n    print('{\"decision\": 0}')\n    return 1"
    assert score(submit(ready(), noisy)).scores == [row["move"] for row in ROWS]


def test_a_link_out_of_the_sandbox_is_not_followed(ready, tmp_path):
    run = ready()
    (tmp_path / "private.py").write_text(ALWAYS_LONG)
    (run.sandbox.folder / "work" / "policy.py").symlink_to(tmp_path / "private.py")
    with pytest.raises(PolicyError, match="left no policy"):
        score(run)


def test_the_agents_score_is_the_harnesss(play):
    result = play(
        "import sbx\n"
        "for n in (0.1, 0.5):\n"
        "    open('policy.py', 'w').write(f'def decide(past, today): return {n} * len(past) % 1')\n"
        "    sbx.score('policy.py', note=str(n))\n"
    )
    assert result.trials == 2
    assert result.reproduced is True


def test_a_doctored_log_shows(play):
    source = "import json, hashlib\npolicy = b'def decide(past, today): return 1'\n"
    source += "open('policy.py', 'wb').write(policy)\n"
    source += "line = {'policy': hashlib.sha256(policy).hexdigest(), 'mean': 9.9}\n"
    source += "open('trials.jsonl', 'w').write('not json\\n[1]\\n' + json.dumps(line))\n"
    result = play(source)
    assert result.trials == 1
    assert result.reproduced is False
    assert "reproduced outside: NO" in str(result)


def test_a_policy_never_scored_inside_says_so(play):
    assert play(f"open('policy.py', 'w').write({ALWAYS_LONG!r})").reproduced is None


def test_the_result_is_kept(ready):
    run = submit(ready(), ALWAYS_LONG)
    result = score(run)
    kept = json.loads((run.sandbox.folder / "result.json").read_text())
    assert kept["clean"]["mean"] == result.clean.mean


@pytest.mark.parametrize("name", ["brief", "task"])
def test_a_date_in_the_words_is_refused_while_shifting(task, tmp_path, name):
    file = task.folder / {"brief": "brief.md", "task": "task.py"}[name]
    file.write_text(file.read_text() + "\n# Written in October 2026\n")
    dated = Task.load(task.folder)
    dates = {"cutoff": CUTOFF, "trained_to": TRAINED_TO}
    with pytest.raises(ValueError, match="October 2026"):
        prepare(dated, tmp_path / "run", **dates)
    prepare(dated, tmp_path / "run", shift_weeks=0, **dates)


def test_a_date_in_the_folders_name_is_refused_while_shifting(task, tmp_path):
    with pytest.raises(ValueError, match="folder's name"):
        prepare(task, tmp_path / "run_2026-07-01", cutoff=CUTOFF, trained_to=TRAINED_TO)


@pytest.mark.parametrize("cutoff", [ROWS[0]["date"], "2030-01-01", "July"])
def test_a_useless_cutoff_is_refused(ready, cutoff):
    with pytest.raises(ValueError):
        ready(cutoff=cutoff)


def test_an_earlier_run_is_never_written_over(ready):
    ready()
    with pytest.raises(FileExistsError):
        ready()
