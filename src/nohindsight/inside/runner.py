"""Hold a policy and answer for it, one session at a time, over stdin and stdout.

The later sessions are not in this process, or on its filesystem: each arrives only after the
policy has answered for the one before.
"""

import json
import os
import sys

import core


def main():
    replies = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)  # so a policy that prints can't garble the replies
    past, decide = [], None
    for line in sys.stdin:
        message = json.loads(line)
        past.extend(message["past"])
        try:
            decide = decide or core.load("/policy/policy.py", "policy").decide
            reply = {"decision": float(decide(past, message["today"]))}
        except BaseException as error:  # whatever it raises, sys.exit included, is its answer
            reply = {"error": f"{type(error).__name__}: {error}"}
        replies.write(json.dumps(reply) + "\n")
        replies.flush()


main()
