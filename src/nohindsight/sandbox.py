"""Running a command where it can see only what it was given, with bubblewrap."""

from __future__ import annotations

import json
import os
import shutil
import signal
import stat
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

SECRETS = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")
LOGIN = "/agent/.claude/.credentials.json"

# What a program needs from /etc to start, and what it needs as well to reach a server.
_ETC = ("ld.so.cache", "alternatives")
_ETC_NETWORK = ("resolv.conf", "nsswitch.conf", "hosts", "ssl", "ca-certificates", "pki")


class SandboxError(RuntimeError):
    pass


@dataclass(frozen=True)
class Sandbox:
    """The mounts that every command of a run shares.

    ``/sbx`` (read-only): the training sessions, the task and the evaluator. ``/work``: the
    agent's own. ``/agent``: its home. ``/usr`` and a few files of ``/etc``, read-only. Nothing
    else of the host is there.
    """

    folder: Path
    packages: Path | None = None
    """A site-packages folder for the agent and its policy to import from, if any."""
    hidden: Sequence[Path] = field(default_factory=tuple)
    """Host paths that the probe checks for."""

    def command(
        self,
        argv: Sequence[str],
        *,
        binds: Mapping[str, Path] | None = None,
        login: Path | None = None,
        network: bool = False,
        work: bool = True,
    ) -> list[str]:
        """The bubblewrap command line. ``binds`` adds read-only mounts, sandbox path to host path.
        ``login`` is a Claude Code credentials file, writable because Claude Code renews it.
        Without ``work``, the agent's own files are left out."""
        bwrap = shutil.which("bwrap")
        if not bwrap:
            raise SandboxError("bubblewrap (bwrap) is not installed; it runs on Linux only")
        out = [bwrap, "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev"]
        for name in ("bin", "sbin", "lib", "lib64"):
            host = Path("/", name)
            if host.is_symlink():
                out += ["--symlink", os.readlink(host), str(host)]
            elif host.exists():
                out += ["--ro-bind", str(host), str(host)]
        for name in _ETC + (_ETC_NETWORK if network else ()):
            host = Path("/etc", name).resolve()  # resolv.conf is often a link out of /etc
            if host.exists():
                out += ["--ro-bind", str(host), f"/etc/{name}"]
        out += ["--ro-bind", str(self.folder / "passwd"), "/etc/passwd"]
        out += ["--tmpfs", "/tmp", "--ro-bind", str(self.folder / "sbx"), "/sbx"]
        base = Path(sys.base_prefix)
        if not base.is_relative_to("/usr"):
            out += ["--ro-bind", str(base), "/opt/python"]
        if self.packages:
            out += ["--ro-bind", str(Path(self.packages).resolve()), "/opt/packages"]
        if work:
            out += ["--bind", str(self.folder / "work"), "/work"]
            out += ["--bind", str(self.folder / "home"), "/agent"]
        for inside, host in (binds or {}).items():
            out += ["--ro-bind", str(Path(host).resolve()), inside]
        if login:
            out += ["--bind", str(login), LOGIN]
        out += ["--remount-ro", "/", "--chdir", "/work" if work else "/tmp"]
        out += ["--unshare-pid", "--unshare-ipc", "--unshare-uts", "--hostname", "sandbox"]
        out += ["--die-with-parent", "--new-session"]
        if not network:
            out += ["--unshare-net"]
        return [*out, "--", *argv]

    @property
    def python(self) -> str:
        """This interpreter, as the sandbox sees it."""
        base = Path(sys.base_prefix)
        root = base if base.is_relative_to("/usr") else Path("/opt/python")
        return str(root / "bin" / f"python{sys.version_info.major}.{sys.version_info.minor}")

    def environment(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        """Built from nothing, so none of the host's variables get in. It is passed to the process
        rather than on the command line, where any user of the machine could read it."""
        path = f"{Path(self.python).parent}:/usr/local/bin:/usr/bin:/bin"
        return {
            "PATH": path,
            "HOME": "/agent",
            "LANG": "C.UTF-8",
            "TERM": "dumb",
            "PYTHONPATH": "/sbx" + (":/opt/packages" if self.packages else ""),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": "0",  # so a policy that iterates over a set repeats itself
            **(extra or {}),
        }

    def probe(
        self,
        *,
        shell: Sequence[str] = (),
        network: bool = False,
        secrets: Mapping[str, str] | None = None,
        login: Path | None = None,
    ) -> None:
        """Try to get out, from inside, and raise if anything worked. ``shell`` wraps the attempt
        as the agent's own commands will be wrapped."""
        hidden = [str(path) for path in self.hidden]
        want = json.dumps({"hidden": hidden, "secrets": SECRETS, "login": LOGIN})
        argv = [*shell, self.python, "/sbx/probe.py", want]
        done = subprocess.run(
            self.command(argv, network=network, login=login),
            env=self.environment(secrets),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if done.returncode:
            raise SandboxError(f"the sandbox didn't start: {done.stderr.strip()}")
        found = json.loads(done.stdout)
        if found:
            raise SandboxError("the sandbox leaks: " + "; ".join(found))


def run_for(
    argv: Sequence[str], env: Mapping[str, str], log: Path, minutes: float
) -> tuple[int, bool]:
    """Run a command with its output in a file, for so many minutes at most. Returns its exit code
    and whether it was stopped by the clock."""
    with open(log, "ab") as out:
        process = subprocess.Popen(
            argv, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True
        )
        try:
            return process.wait(timeout=minutes * 60), False
        except subprocess.TimeoutExpired:
            return kill(process), True
        except BaseException:
            kill(process)
            raise


def kill(process: subprocess.Popen) -> int:
    """Everything in the sandbox goes with it: they share a process namespace."""
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGKILL)
    return process.wait()


def read_plain(path: Path) -> bytes | None:
    """A file the agent wrote, or None. It is read on the host, so a link, which could point at
    any file here, is refused, and so is anything else that isn't a plain file."""
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with open(handle, "rb") as file:
        return file.read() if stat.S_ISREG(os.fstat(handle).st_mode) else None


def lines(data: bytes | None) -> Iterable[dict]:
    """The JSON objects in a log, skipping anything that isn't one."""
    for line in (data or b"").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            yield entry
