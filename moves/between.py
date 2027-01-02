"""Runs as root on the first server: kills its worker between the moment the
cluster has the switch of a machine and the moment the worker has noted it.

    between.py MACHINE TO

That is a few milliseconds. So once the worker has noted on disk that it
prepared the switch, this stops it and lets it go on, a millisecond at a time,
and looks each time at what the cluster has and at what the worker noted. It
prints when it killed it and what it found, and when another worker was there.

If it misses that moment it kills nothing, and a worker that it did not kill goes
on, also after an error or when this is told to end. Only if this is itself killed
with SIGKILL can nobody see to that. Then the worker may be left stopped, and its
machines with it: `sudo systemctl kill -s CONT virtax-worker` lets it go on.
"""
import contextlib
import datetime
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HELD = Path("/var/lib/virtax/worker/held.json")
HOME = Path("/home/ubuntu")
UNIT = "virtax-worker"
WAIT_SECONDS, BACK_SECONDS, ASK_SECONDS = 600, 30, 5
# The machine's last pages are laid first, which takes longer than this.
BEFORE_STEPS, STEP, LOOK_EVERY, MOST_STEPS = 0.1, 0.001, 0.0005, 400


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def process():
    shown = subprocess.run(["systemctl", "show", UNIT, "-p", "MainPID", "--value"], capture_output=True, text=True)
    return int(shown.stdout.strip() or 0)


def noted(machine):
    """What the worker has on its disk of the machine's move: one word, or none."""
    try:
        unfinished = json.loads(HELD.read_bytes()).get(machine, {}).get("unfinished") or {}
    except (OSError, ValueError):
        return ""
    return next(iter(unfinished), "")


def reached():
    """How vx finds the cluster. The key is on no command line."""
    told = subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split()
    api = next(at for at in told if at.startswith("10.128") and not at.endswith(".250"))
    return {**os.environ, "VIRTAX_API": api, "VIRTAX_API_KEY": (HOME / ".vx-key").read_text().strip()}


def placed_on(machine, env):
    """None where the cluster did not say so in time: the worker stands still meanwhile."""
    asked = [HOME / ".local/bin/vx", "machine", "get", machine, "--json"]
    try:
        said = subprocess.run(asked, env=env, capture_output=True, text=True, timeout=ASK_SECONDS)
    except subprocess.TimeoutExpired:
        return None
    return json.loads(said.stdout).get("on") if said.returncode == 0 else None


def step_until_agreed(machine, to, worker, env):
    """Leaves the worker stopped where the cluster has the switch, or the worker
    has noted it, whichever is seen first. None if neither came."""
    for step in range(MOST_STEPS):
        os.kill(worker, signal.SIGSTOP)
        on, note = placed_on(machine, env), noted(machine)
        if on == to or note != "prepared":
            return {"note": note, "on": on, "to": to, "steps": step}
        os.kill(worker, signal.SIGCONT)
        time.sleep(STEP)
    return None


def prepared_by(machine):
    """The worker that noted that it prepared the switch."""
    until = time.monotonic() + WAIT_SECONDS
    while noted(machine) != "prepared":
        if time.monotonic() > until:
            sys.exit("no switch was prepared")
        time.sleep(LOOK_EVERY)
    # Asked for only now: the one from before the wait may have ended, and its number be another's.
    return process() or sys.exit("there is no worker to kill")


def kill_between(machine, to, worker, env):
    """Kills the worker in that moment, or lets it go on."""
    killed = False
    try:
        found = step_until_agreed(machine, to, worker, env)
        if found is None:
            sys.exit("the switch was not agreed")
        if found["on"] != to or found["note"] != "prepared":
            sys.exit(f"missed the moment, and killed nothing: {found}")
        os.kill(worker, signal.SIGKILL)
        killed = True
        print("killed", now(), 0, worker, json.dumps(found, separators=(",", ":")), flush=True)
    finally:
        if not killed:
            with contextlib.suppress(ProcessLookupError):
                os.kill(worker, signal.SIGCONT)


def main():
    machine, to = sys.argv[1:3]
    # Told to end, or cut off from whoever began it, it leaves through `finally`.
    for told in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(told, lambda number, _: sys.exit(f"ended by signal {number}"))
    env = reached()
    worker = prepared_by(machine)
    time.sleep(BEFORE_STEPS)
    kill_between(machine, to, worker, env)
    until = time.monotonic() + BACK_SECONDS
    while process() in (0, worker) and time.monotonic() < until:
        time.sleep(0.1)
    print("back", now(), process(), flush=True)


if __name__ == "__main__":
    main()
