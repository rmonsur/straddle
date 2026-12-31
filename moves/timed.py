"""The load and the move of an announced run, at a second that is kept.

All that a run needs is read and set up first. Only then is the load let go, and
the move is asked for on the first server itself, by its own clock: neither this
computer nor its network is part of the time, and the answer waits there until
it is read.
"""
import os
import subprocess
import time

import servers

LOOKS_EVERY = 3
# The programs are read this long before the move, so that reading holds up nothing.
READ_BEFORE = 15


def cluster(*words):
    done = subprocess.run(["scripts/cluster", *words], capture_output=True, text=True, check=True)
    return done.stdout.split()


def go(machine):
    """Lets the load go, and says between which two times of the first server that was."""
    first, last = map(float, cluster("go", machine))
    return {"go": [first, last], "target_s": float(os.environ["AFTER"])}


def wait_to_read(timing):
    now = float(servers.read("one", "date +%s.%N"))
    time.sleep(max(0.0, timing["go"][1] + timing["target_s"] - READ_BEFORE - now))


def told(name, kind):
    return servers.read("one", f"cat timed/{name}.{kind} 2> /dev/null").strip()


def move(record, timing, kept, within):
    """Moves the machine at its second. What vx said and when is the first server's to tell."""
    name, at = f"{record['machine']}-{int(timing['go'][1])}", timing["go"][1] + timing["target_s"]
    cluster("vx-at", str(at), name, "machine", "move", record["machine"], "--to", record["to"], "--wait")
    until = time.monotonic() + timing["target_s"] + within
    while not (status := told(name, "exit")) and time.monotonic() < until:
        time.sleep(LOOKS_EVERY)
    asked, answered = told(name, "asked"), told(name, "answered")
    kept.keep("vx", told(name, "out") + "\n")
    done = {**timing, "asked": float(asked), "load_s": round(float(asked) - timing["go"][1], 3)} if asked else timing
    if not status:
        return {"timing": done, "vx_exit": None, "vx_seconds": None}
    took = float(answered) - float(asked)
    print(f"asked {done['load_s']:.2f} s after the load began, and vx answered after {took:.1f} s", flush=True)
    return {"timing": {**done, "answered": float(answered)}, "vx_exit": int(status), "vx_seconds": round(took, 1)}


def stay(timing, kept, seconds):
    """The run beside the moves: the same span, and nothing is asked for."""
    now = float(servers.read("one", "date +%s.%N"))
    at = timing["go"][1] + timing["target_s"]
    time.sleep(max(0.0, at - now) + seconds)
    kept.keep("vx", "")
    return {"timing": {**timing, "asked": at, "load_s": timing["target_s"]}}
