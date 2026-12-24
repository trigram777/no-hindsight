# no-hindsight

Test an LLM agent on historical data without letting it read, or remember, the answers.

Ask an agent to find a rule in past data, score the rule on later data, and the score can be
worthless in three ways. The later data may have been within its reach. The model may have read
about those very dates in training. Or it may recognize the events themselves, whatever they are
dated. This package runs the agent in a sandbox that closes the first two, and scores the sessions
exposed to the third apart from those that can't be.

| the agent could | what stops it |
|---|---|
| read ahead | Sessions from the cutoff on are not hidden by an instruction. They are not on its filesystem, it has no network, and its policy is shown each one only after answering for the one before. |
| remember a date | Every date is moved by 20 × 364 days, which keeps weekdays, and dates, months, quarters, years and US holidays are taken out of the text. |
| recognize an event | Nothing can stop this, so only sessions after the model's training data ended count as evidence. Earlier ones are reported on a line of their own. |

It grew out of [a team of LLM research agents](https://hepteract.com/agents/) that I ran on an
options-research system. That harness is private. This is a small, general version of its controls,
written from scratch.

## Do the controls work?

[`examples/cheats.py`](examples/cheats.py) pits three cheats and one honest agent against them. No
model is involved: each is a short script with one trick, so what it ought to score is known. Memory
is played by a lookup table of the sessions that a model would have read about. The data is random,
with a weak real signal in it for the honest agent to find.

```text
mean score per held-out session         no control    + withheld     + shifted  + clean only
reads ahead in the file                       0.79          0.00          0.00          0.00
remembers the dates                           0.36          0.36          0.00          0.00
recognizes the day by its reading             0.36          0.36          0.36          0.00
honest: follows the reading                   0.27          0.27          0.27          0.32
```

Controls are added from left to right. Each stops the cheat it was made for and none of the others,
and the honest agent's score survives them all. Without them, all three cheats beat it. (Its last
figure differs because it covers only the 125 clean sessions, not all 250.)

## Using it

It needs Linux, Python 3.11 or later and [bubblewrap](https://github.com/containers/bubblewrap)
(`apt install bubblewrap`), and has no Python dependencies.

```bash
pip install git+https://github.com/trigram777/no-hindsight
```

A task is a folder with three files:

- **`data.csv`**: one row per session, oldest first, with a `date` column.
- **`task.py`**: which columns are known before deciding, and how a decision is scored.
- **`brief.md`**: what you want from the agent, in your own words.

```python
# task.py
KNOWN = ("reading",)


def score(decision, row):
    return max(-1.0, min(1.0, decision)) * row["move"]
```

```python
from nohindsight import ClaudeCode, Task, run_agent

result = run_agent(
    Task.load("my-task"),
    ClaudeCode("claude-haiku-5-5", budget_usd=0.50, minutes=10),
    "runs/first",  # a new folder, which keeps everything the agent wrote
    cutoff="2026-03-02",  # the first session it can't see
    trained_to="2026-06-30",  # the last day of the model's training data, from its maker
)
print(result)
result.clean.mean, result.clean.t
```

The agent works in its sandbox and leaves one file, `policy.py`, with a function
`decide(past, today)`. The harness then scores that file in a second sandbox, session by session.

[`examples/claude_agent.py`](examples/claude_agent.py) runs Claude Code on the toy task above. It
signs in as you are signed in to Claude Code on the machine, so a subscription is enough. If
`ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` is set, it uses that instead, and a key is billed by
the token. The budget is counted at list price either way. `Script("agent.py")` runs a Python file instead, which is how to put a plain
optimizer through the same test. Any other agent is an object with a `launch(sandbox)` method;
[`agents.py`](src/nohindsight/agents.py) has both of these as models.

In one run of that example, Claude Haiku 5.5 took 6 turns and $0.003 at list price. It found the
signal, logged one trial, and submitted `0.22 * reading`:

```text
per session                   sessions      mean       t
training                           250   +0.0472    2.92
held out, may be remembered        125   +0.0452    3.44
held out, after training data      125   +0.0730    3.53

trials logged: 1 (a lower bound)
its own score reproduced outside: yes
```

The mean is far below the honest script's 0.32 because its positions are small, not because it
missed anything: the script bets the full amount every session, and its t on the same clean sessions
is 3.57. The model never tried to get around a control, so this shows that the harness works with a
real model, not that it holds against one that cheats.

### What the result says

- **`clean`** is the evidence: held out, and later than the model's training data.
- **`recallable`** is held out, but the model may have read about it. If it is much better than
  `clean`, suspect memory.
- **`trials`** counts the policies the agent logged a score for. It is a lower bound: an agent can
  read the training data directly and search it without logging anything. One of mine did.
- **`reproduced`** says whether the agent's own last score of its policy is what the harness gets.

To see how much a control matters for a real model, run the same task with it off: `shift_weeks=0`
or `withhold=False`.

### The sandbox

Before each launch, a probe tries to get out from inside, and the run is refused if anything works.
It looks for your home, the task and run folders, a writable mount, a network and a credential. The
tests open each of those holes in turn to check that the probe notices.

Claude Code itself needs the network to reach its API, and holds the credential. The shell it runs
commands in has neither, its file tools are told to refuse the login file, and it is given no web
tools.

On Ubuntu, AppArmor gets in the way: version 26.04 lets `bwrap` make a sandbox but not a second one
inside it, which is how Claude Code's shell loses the network. The run is then refused with `No
permissions to create a new namespace`. This lifts the restriction, for every program on the
machine, until the next restart:

```bash
sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0
sudo apparmor_parser -R /etc/apparmor.d/bwrap-userns-restrict
```

## What it can't do

- **Hide that the dates moved.** The agent is told so. It isn't told by how much, but gaps in your
  calendar (which weekdays are missing) or a famous run of numbers could give it away. That is why
  the clean sessions are the only evidence.
- **Find every clue in your data.** It moves dates and scrubs text. A price level, a version number
  or a person's name can place a row in time just as well. Rescale or drop those yourself.
- **Vouch for `trained_to`.** The date is the model maker's, and a model may know a little of what
  came later.
- **Give you more clean data.** Sessions after the training data are few, so a real effect often
  can't be told from luck. The t beside each mean assumes that sessions are roughly independent.
- **Contain a determined attacker.** This is a barrier against leaks, built on Linux namespaces. It
  is not a virtual machine.

## Development

```bash
uv run pytest -n auto
uv run ruff check
uv run python examples/cheats.py    # the table above
```

One test compares that table with what the example prints, so the two can't drift apart.

## License

MIT. By [Chris Coleman](https://hepteract.com). All the data here is random.
