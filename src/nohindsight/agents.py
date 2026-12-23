"""The agents that can be put in the sandbox. One is anything with ``launch(sandbox) -> dict``."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .sandbox import SECRETS, Sandbox, SandboxError, lines, run_for

SHELL = "/sbx/bash"
TOOLS = "Bash,Read,Write,Edit,Glob,Grep"


@dataclass(frozen=True)
class Script:
    """A Python file in place of a model: a baseline, an optimizer, or a known cheat."""

    path: str | Path
    minutes: float = 10

    def launch(self, sandbox: Sandbox) -> dict[str, Any]:
        sandbox.probe()
        code, stopped = run_for(
            sandbox.command(
                [sandbox.python, "/opt/agent.py"], binds={"/opt/agent.py": Path(self.path)}
            ),
            sandbox.environment(),
            sandbox.folder / "agent.log",
            self.minutes,
        )
        return {"exit": code, "stopped": stopped}


@dataclass(frozen=True)
class ClaudeCode:
    """Claude Code, headless. It needs ANTHROPIC_API_KEY or CLAUDE_CODE_OAUTH_TOKEN (from
    ``claude setup-token``) in the environment.

    The network is there for its own process, which has to reach the API. The commands it runs
    get a shell with no network and no credential, and it has no web tools.
    """

    model: str
    budget_usd: float
    minutes: float = 30
    binary: str | Path = "claude"

    def launch(self, sandbox: Sandbox) -> dict[str, Any]:
        secret = {name: os.environ[name] for name in SECRETS if os.environ.get(name)}
        if not secret:
            raise SandboxError(f"set {' or '.join(SECRETS)} to run Claude Code")
        binary = shutil.which(self.binary)
        if not binary:
            raise SandboxError(f"{self.binary} is not installed")
        sandbox.probe(shell=[SHELL, "-c", 'exec "$@"', "-"], network=True, secrets=secret)
        argv = ["/opt/claude", "-p", "Read /sbx/BRIEF.md and carry it out.", "--model", self.model]
        argv += ["--tools", TOOLS, "--allowedTools", TOOLS, "--permission-mode", "dontAsk"]
        argv += ["--strict-mcp-config", "--max-budget-usd", str(self.budget_usd)]
        argv += ["--output-format", "stream-json", "--verbose"]
        log = sandbox.folder / "agent.log"
        code, stopped = run_for(
            sandbox.command(argv, binds={"/opt/claude": Path(binary)}, network=True),
            sandbox.environment(
                {
                    **secret,
                    "SHELL": SHELL,
                    "CLAUDE_CODE_SHELL": SHELL,
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                }
            ),
            log,
            self.minutes,
        )
        end = [event for event in lines(log.read_bytes()) if event.get("type") == "result"]
        last = end[-1] if end else {}
        return {
            "exit": code,
            "stopped": stopped,
            "outcome": last.get("subtype"),
            "cost_usd": last.get("total_cost_usd"),
            "turns": last.get("num_turns"),
        }
