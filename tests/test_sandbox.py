"""The probe must pass, and must fail when a hole is opened for it to find."""

import dataclasses
import json
import os
import socket
import subprocess
import time

import pytest

from nohindsight import ClaudeCode, SandboxError, Script

SECRET = {"ANTHROPIC_API_KEY": "not-a-real-key"}
SHELL = ["/sbx/bash", "-c", 'exec "$@"', "-"]


def inside(run, code, **options):
    box = run.sandbox
    argv = box.command([box.python, "-c", code], **options)
    return subprocess.run(argv, env=box.environment(), capture_output=True, text=True, timeout=60)


def test_nothing_gets_out(ready):
    box = ready().sandbox
    box.probe()
    box.probe(shell=SHELL, network=True, secrets=SECRET)


def test_the_probe_sees_the_network(ready):
    with pytest.raises(SandboxError, match="network"):
        ready().sandbox.probe(network=True)


def test_the_probe_sees_a_credential(ready):
    with pytest.raises(SandboxError, match="credential is in the environment"):
        ready().sandbox.probe(secrets=SECRET)


def test_the_probe_sees_a_host_path(ready):
    box = dataclasses.replace(ready().sandbox, hidden=("/usr/bin",))
    with pytest.raises(SandboxError, match="/usr/bin can be seen"):
        box.probe()


def test_the_probe_sees_a_writable_mount(ready, monkeypatch):
    box = ready().sandbox
    command = type(box).command

    def careless(*args, **options):
        argv = command(*args, **options)
        argv[argv.index("/sbx") - 2] = "--bind"
        return argv

    monkeypatch.setattr(type(box), "command", careless)
    with pytest.raises(SandboxError, match="/sbx can be written to"):
        box.probe()


def test_only_the_training_sessions_are_there(ready):
    run = ready()
    held_out = [str(row["move"]) for row in run.rows[run.cut :]]
    look = "import os, sys\nfor top in ('/sbx', '/work', '/agent', '/tmp', '/etc'):\n"
    look += " for at, _, names in os.walk(top):\n  for name in names:\n"
    look += "   try: print(open(os.path.join(at, name)).read())\n   except Exception: pass"
    seen = inside(run, look).stdout
    assert str(run.rows[0]["move"]) in seen
    assert not [move for move in held_out if f",{move}\n" in seen]
    assert not [row["date"] for row in run.task.rows if row["date"] in seen]


def test_the_hosts_variables_stay_out(ready, monkeypatch):
    monkeypatch.setenv("SOMETHING_PRIVATE", "1")
    names = json.loads(
        inside(ready(), "import json, os; print(json.dumps(list(os.environ)))").stdout
    )
    assert "SOMETHING_PRIVATE" not in names
    assert "PATH" in names


def test_the_clock_stops_an_agent_and_its_children(ready, tmp_path):
    script = tmp_path / "agent.py"
    nap = f"{54321 + os.getpid()}"  # its own, so tests running beside this one don't count
    script.write_text(f"import subprocess; subprocess.run(['sleep', '{nap}'])")
    assert Script(script, minutes=0.02).launch(ready().sandbox)["stopped"]
    deadline = time.monotonic() + 5
    while subprocess.run(["pgrep", "-f", f"^sleep {nap}$"], capture_output=True).stdout:
        assert time.monotonic() < deadline, "a child outlived the sandbox"
        time.sleep(0.05)


# A stand-in for the claude program: it reports what it was given, tries its shell, and submits.
STUB = r"""#!/bin/bash
printf '%s\n' "$@" > /work/argv
[ -n "$ANTHROPIC_API_KEY" ] && echo yes > /work/key
"$CLAUDE_CODE_SHELL" -c 'env; cat /proc/[0-9]*/environ; cat /proc/net/dev' > /work/shell 2>&1
echo 'def decide(past, today): return 1' > /work/policy.py
echo 'a line that is not JSON'
echo '{"type": "result", "subtype": "success", "total_cost_usd": 0.12, "num_turns": 3}'
"""


def test_claude_code_has_the_key_and_its_shell_does_not(ready, tmp_path, monkeypatch):
    stub = tmp_path / "claude"
    stub.write_text(STUB)
    stub.chmod(0o755)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    run = ready()
    agent = ClaudeCode("some-model", budget_usd=0.25, binary=stub)
    assert agent.launch(run.sandbox) == {
        "exit": 0,
        "stopped": False,
        "outcome": "success",
        "cost_usd": 0.12,
        "turns": 3,
    }
    work = run.sandbox.folder / "work"
    assert (work / "key").exists()
    shell = (work / "shell").read_text()
    assert "PATH=" in shell and "lo:" in shell
    assert "not-a-real-key" not in shell
    others = [name for _, name in socket.if_nameindex() if name != "lo"]
    assert not [name for name in others if f"{name}:" in shell]
    argv = (work / "argv").read_text().splitlines()
    assert argv[argv.index("--max-budget-usd") + 1] == "0.25"
    assert argv[argv.index("--tools") + 1] == "Bash,Read,Write,Edit,Glob,Grep"


@pytest.fixture
def signed_in(tmp_path, monkeypatch):
    """A made-up Claude Code login in a made-up home."""
    for name in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "me"))
    login = tmp_path / "me" / ".claude" / ".credentials.json"
    login.parent.mkdir(parents=True)
    login.write_text("not-a-real-login")
    return login


def test_the_probe_sees_the_login_and_the_shell_hides_it(ready, signed_in):
    box = ready().sandbox
    with pytest.raises(SandboxError, match="login can be read"):
        box.probe(login=signed_in)
    box.probe(shell=SHELL, network=True, login=signed_in)


def test_claude_code_uses_and_renews_the_login_its_shell_cannot_read(ready, signed_in, tmp_path):
    stub = tmp_path / "claude"
    stub.write_text("""#!/bin/bash
login=~/.claude/.credentials.json
cat $login > /work/own
"$CLAUDE_CODE_SHELL" -c "cat $login; echo forged > $login; echo ran" > /work/shell 2>&1
echo renewed > $login
""")
    stub.chmod(0o755)
    run = ready()
    assert ClaudeCode("some-model", 0.25, binary=stub).launch(run.sandbox)["exit"] == 0
    work = run.sandbox.folder / "work"
    assert (work / "own").read_text() == "not-a-real-login"
    shell = (work / "shell").read_text()
    assert "ran" in shell and "not-a-real-login" not in shell
    assert signed_in.read_text() == "renewed\n"


def test_claude_code_needs_a_way_to_sign_in(ready, signed_in):
    signed_in.unlink()
    with pytest.raises(SandboxError, match="sign in to Claude Code"):
        ClaudeCode("some-model", budget_usd=0.25).launch(ready().sandbox)
