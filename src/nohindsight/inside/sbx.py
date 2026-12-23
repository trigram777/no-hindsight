"""What an agent uses inside its sandbox: `import sbx`.

sbx.rows()                    the training sessions, a list of dicts, oldest first
sbx.score("policy.py", note)  score a policy on them; every call is logged as a trial
"""

import hashlib
import json
import math
import statistics

import core

TRIALS = "/work/trials.jsonl"
_task = core.load("/sbx/task.py", "task")


def rows():
    return core.read_rows("/sbx/train.csv")


def score(path="policy.py", note=""):
    with open(path, "rb") as file:
        digest = hashlib.sha256(file.read()).hexdigest()
    scores = core.walk(core.load(path, "policy").decide, rows(), _task.KNOWN, _task.score)
    mean = statistics.fmean(scores)
    spread = statistics.stdev(scores) if len(scores) > 1 else 0.0
    out = {
        "sessions": len(scores),
        "mean": mean,
        "t": mean / spread * math.sqrt(len(scores)) if spread else None,
    }
    with open(TRIALS, "a") as file:
        file.write(json.dumps({"policy": digest, "note": note, **out}) + "\n")
    return out
