"""Put Claude Code to the toy task. This one costs money, up to the budget.

    ANTHROPIC_API_KEY=... python examples/claude_agent.py --model claude-haiku-5-5 --budget 0.50

A subscription works too: set CLAUDE_CODE_OAUTH_TOKEN to what `claude setup-token` prints.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import toy
from cheats import CUTOFF, ROWS, TRAINED_TO

from nohindsight import ClaudeCode, Task, run_agent

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--budget", type=float, default=0.50, help="dollars, at most")
    parser.add_argument("--minutes", type=float, default=10)
    parser.add_argument("--out", type=Path, default=Path("claude-run"), help="a new folder")
    args = parser.parse_args()
    task = Task.load(toy.write(args.out / "task", ROWS))
    agent = ClaudeCode(args.model, args.budget, args.minutes)
    result = run_agent(task, agent, args.out / "run", cutoff=CUTOFF, trained_to=TRAINED_TO)
    print(result)
    print(result.agent)
