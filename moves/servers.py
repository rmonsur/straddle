"""How the checks reach the two servers and virtax, through scripts/."""
import json
import os
import subprocess
import time

SERVERS = {"one": "dev", "two": "dev2"}
SSH_FAILED = 255
TRIES = 4
# The last line of what was read whole: a connection that broke has none.
WHOLE = "-- read whole --"
UNIT = "virtax-worker"


class Unreachable(Exception):
    """A server did not answer: nothing is known from that."""


def on(server, command, tries=1):
    """What `command` printed on `server`, and its exit status."""
    env = {**os.environ, "STRADDLE_SERVER": SERVERS[server]}
    for left in reversed(range(tries)):
        done = subprocess.run(["scripts/dev", "run", command], env=env, capture_output=True, text=True, errors="replace")
        if done.returncode != SSH_FAILED or not left:
            break
        time.sleep(1)
    return done.stdout, done.returncode


def read(server, command):
    """What a command that changes nothing printed, whole or not at all."""
    for left in reversed(range(TRIES)):
        out, _ = on(server, f"{command}; echo '{WHOLE}'")
        said, end, _ = out.rpartition(WHOLE)
        if end:
            return said
        time.sleep(1 if left else 0)
    raise Unreachable(f"{server} did not answer")


def cursor(server):
    """Where the worker's journal ends now: also a restart of the server keeps it."""
    said = read(server, f"sudo journalctl -u {UNIT} -n 0 --show-cursor")
    found = [line.split("-- cursor: ", 1)[1].strip() for line in said.splitlines() if "-- cursor: " in line]
    if not found:
        raise Unreachable(f"the journal of {server} has no end")
    return found[0]


def journal(server, since, words):
    """The lines since a cursor that hold one of `words`, and nothing else of the server."""
    wanted = " ".join(f"-e '{word}'" for word in words)
    return read(server, f"sudo journalctl -u {UNIT} --after-cursor '{since}' -o cat --no-pager | grep -F {wanted}")


def clock(server):
    return read(server, "date -u +%Y-%m-%dT%H:%M:%S.%6NZ").strip()


def boot(server):
    return read(server, "cat /proc/sys/kernel/random/boot_id").strip()


def vx(*words, timeout=None):
    """What vx said, and its exit status; None when it did not end in time."""
    try:
        done = subprocess.run(["scripts/cluster", "vx", *words], capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return "vx did not answer in time", None
    return done.stdout + (done.stderr if done.returncode else ""), done.returncode


def asked(*words):
    """What vx knows, as JSON; nothing when it did not say."""
    for _ in range(TRIES):
        said, status = vx(*words, "--json", timeout=60)
        if status == 0:
            try:
                return json.loads(said)
            except ValueError:
                pass
        time.sleep(1)
    return {}


def machine(name):
    found = asked("machine", "get", name)
    return {"on": found.get("on"), "phase": found.get("phase")}


def build(server):
    """Which programs run there, so that a result can be told from another build's."""
    said = read(server, "sha256sum /usr/local/bin/virtax-worker /usr/local/bin/virtax-vmm | cut -c1-16; "
                        "cat /sys/module/virtax_host/srcversion; uname -r; "
                        "sudo grep -c '^move_late = true' /etc/virtax/worker.toml").split()
    return dict(zip(("worker", "vmm", "host_module", "kernel", "move_late"), said))
