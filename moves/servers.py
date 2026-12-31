"""How the checks reach the two servers and virtax, through scripts/."""
import json
import os
import subprocess
import time

SERVERS = {"one": "dev", "two": "dev2"}
SSH_FAILED = 255
TRIES = 4
# A reading changes nothing, so it may wait until this computer has its network again.
READING_TRIES = 60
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
    for left in reversed(range(READING_TRIES)):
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


def beside(*ours):
    """The names of all other machines that run: they take from the same
    processors. None when virtax did not say, which is not the same as no machine."""
    listed = asked("machine", "list").get("machines")
    return None if listed is None else sorted(m.get("name") or m["id"] for m in listed if m.get("phase") == "running" and m["id"] not in ours)


def shape(name):
    """What the machine is: its processors, its memory, and the image it runs."""
    is_now = asked("machine", "get", name).get("shape") or {}
    disks = [device["disk"] for device in is_now.get("devices", []) if device.get("name") == "boot"]
    says = asked("disk", "get", disks[0]).get("says") or {} if disks else {}
    return {"cpus": is_now.get("cpus"), "memory": is_now.get("memory"), "image": says.get("image")}


def machine(name):
    found = asked("machine", "get", name)
    return {"on": found.get("on"), "phase": found.get("phase")}


def build(server):
    """Which programs run there, so that a result can be told from another build's."""
    said = read(server, "sha256sum /usr/local/bin/virtax-worker /usr/local/bin/virtax-vmm | cut -d' ' -f1; "
                        "cat /sys/module/virtax_host/srcversion; uname -r; "
                        "sudo grep -c '^move_late = true' /etc/virtax/worker.toml; cat /usr/local/share/straddle-built-from").split()
    return dict(zip(("worker", "vmm", "host_module", "kernel", "move_late", "built_from"), said))


def clock_error(server):
    """How far its clock may be off, in ms, as its own chrony has it."""
    fields = read(server, "chronyc -c tracking").strip().split(",")
    offset, delay, dispersion = (abs(float(fields[at])) for at in (4, 10, 11))
    return round((offset + delay / 2 + dispersion) * 1000, 3)


def revisions():
    """The commit of these checks; with a + when something was changed since."""
    def git(*words):
        return subprocess.run(["git", *words], capture_output=True, text=True, check=True).stdout.strip()
    return {"straddle": git("rev-parse", "HEAD") + ("+" if git("status", "--porcelain", "--untracked-files=no") else "")}
