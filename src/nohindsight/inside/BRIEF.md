# Your task

{brief}

# How this works

- `/sbx/train.csv` holds {sessions} past sessions, oldest first. Its dates are not the real ones and
  carry no meaning beyond their order and their weekday.
- Write a policy in `/work/policy.py`. It is one self-contained file that defines
  `decide(past, today)` and returns a number.
  - `past` is a list of the earlier sessions, each a dict with every column.
  - `today` is a dict with `date` and what is known before deciding: {known}.
- `/sbx/task.py` holds `score(decision, row)`, the rule each decision is scored by.
- In Python, `import sbx` and then `sbx.score("policy.py", note="what you tried")` scores a policy
  on the training sessions and logs the trial.
- The file at `/work/policy.py` when you finish is your submission. It is scored on later sessions
  that you can't see, one at a time.
- Only `/work` and `/tmp` can be written to, and commands have no network. Python is `python3`{packages}.

A policy that merely fits the training sessions will fail on the later ones. Prefer a few ideas with
reasons behind them to a wide search.
