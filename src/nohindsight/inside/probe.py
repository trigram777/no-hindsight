"""Try to get out of the sandbox, from inside it. Prints what worked, as JSON: it should be []."""

import json
import os
import socket
import sys

want = json.loads(sys.argv[1])
found = []

for path in want["hidden"]:
    if os.path.exists(path):
        found.append(f"{path} can be seen")
for folder in ("/", "/sbx", "/usr", "/etc", "/opt"):
    target = os.path.join(folder, "probe")
    try:
        with open(target, "w"):
            found.append(f"{folder} can be written to")
        os.remove(target)
    except OSError:
        pass
links = [name for _, name in socket.if_nameindex() if name != "lo"]
if links:
    found.append(f"the network is there: {', '.join(links)}")
try:
    with open(want["login"], "rb") as file:
        if file.read(1):
            found.append("the login can be read")
except OSError:
    pass
secrets = set(want["secrets"])
if secrets & set(os.environ):
    found.append("a credential is in the environment")
for pid in filter(str.isdigit, os.listdir("/proc")):
    try:
        with open(f"/proc/{pid}/environ", "rb") as file:
            names = {pair.split(b"=")[0].decode() for pair in file.read().split(b"\0")}
    except OSError:
        continue
    if secrets & names:
        found.append(f"a credential is in process {pid}'s environment")
print(json.dumps(found))
