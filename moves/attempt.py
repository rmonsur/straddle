"""Makes one move and keeps all that shows how it went, for moves/report.py.

    attempt.py MACHINE LOG RATE EXPECTED [FAULT] [CLIENT]

EXPECTED is `late`, `ordinary` or `abort`: how the move is to end. `open` says
nothing beforehand, and with `still` the machine is not moved at all. FAULT is one
of moves/faults.py, or `none`. With CLIENT the machine is a database, else one
of moves/writer.py. What it reads is LOG.*, all of it of this one move.
"""
import json
import os
import sys
import threading
import time
from pathlib import Path

import faults
import programs
import servers
import shaping
import timed
import verdict
from journal import events, named
from record import LOOKS_TWICE

MOVE_SECONDS = int(os.environ.get("GIVE_UP", "420"))
SETTLE_SECONDS = 300
LOOKS_EVERY = 3
# As long as a move that is called off, and then some.
STILL_SECONDS = 240


class Kept:
    """The files of one attempt."""

    def __init__(self, log):
        self.log = log

    def keep(self, kind, text):
        Path(f"{self.log}.{kind}").write_text(text)
        return text


def begin(machine, rate, expected):
    """What is known before the move. Nothing is moved from an unknown place."""
    was = servers.machine(machine)
    if was["on"] not in servers.SERVERS or was["phase"] != "running":
        sys.exit(f"{machine} runs on no known server: {was}")
    to = next(name for name in servers.SERVERS if name != was["on"])
    slowed = {name: servers.read(name, shaping.ASK) for name in servers.SERVERS}
    return {"format": LOOKS_TWICE, "machine": machine, "from": was["on"], "to": to, "expected": expected, "rate": rate,
            "machine_is": servers.shape(machine), "revisions": servers.revisions(),
            "shaped": {name: shaping.is_as_asked(rate, said) for name, said in slowed.items()},
            "link": {name: {"before": shaping.sent(said)} for name, said in slowed.items()},
            "builds": {name: servers.build(name) for name in servers.SERVERS},
            "clocks": {name: servers.clock_error(name) for name in servers.SERVERS},
            "build": os.environ.get("BUILD", ""), "set": os.environ.get("SET", ""),
            "writers": int(os.environ.get("PROCS", "4")),
            "began": {name: servers.clock(name) for name in servers.SERVERS},
            "cursors": {"source": servers.cursor(was["on"]), "target": servers.cursor(to)}}


def read_journals(record, cursors, kept):
    sides = {"source": record["from"], "target": record["to"]}
    return {side: events(kept.keep(side, servers.journal(name, cursors[side], [record["machine"]])), record["machine"])
            for side, name in sides.items()}


def is_over(expected, seen):
    """Whether the journals say all that a move of this kind ends with."""
    source, target = seen["source"], seen["target"]
    if named("lost", target) or named("lost", source) or named("abort", source):
        return True
    if expected in (verdict.LATE, verdict.OPEN) and (named("pull", target) or not named("run", target)):
        return bool(named("complete", target) and named("release", source))
    return bool(named("run", target) and named("switch", source))


def settle(record, cursors, kept):
    """Waits for the end of the move, and says whether it came: asking again
    for a page is no end."""
    for _ in range(SETTLE_SECONDS // LOOKS_EVERY):
        if is_over(record["expected"], read_journals(record, cursors, kept)):
            return True
        time.sleep(LOOKS_EVERY)
    return False


def move(record, fault, cursors, kept):
    """Moves the machine; the fault happens on the way, once it runs there. One
    that could not be made to happen stays in the record as one that did not."""
    done = {"kind": fault, "happened": False, "why": "it was not tried"}

    def break_it():
        try:
            now = faults.happen(fault, record, cursors)
        except Exception as error:
            done["why"] = f"{type(error).__name__}: {error}"
            raise
        done.clear()
        done.update(now)

    breaking = threading.Thread(target=break_it) if fault else None
    if breaking:
        breaking.start()
    began = time.monotonic()
    said, status = servers.vx("machine", "move", record["machine"], "--to", record["to"], "--wait", timeout=MOVE_SECONDS)
    took = time.monotonic() - began
    kept.keep("vx", said)
    print(f"vx answered after {took:.0f} s: {(said.strip().splitlines() or ['nothing'])[-1]}", flush=True)
    if breaking:
        breaking.join()
    return {"vx_exit": status, "vx_seconds": round(took), **({"fault": done} if fault else {})}


def finish(record, program, cursors, kept):
    program.go_on(kept)
    record["after"] = servers.machine(record["machine"])
    record["beside_after"] = servers.beside(record["machine"], *program.others)
    for name in servers.SERVERS:
        said = servers.read(name, shaping.ASK)
        record["link"][name].update(after=shaping.sent(said), stayed=shaping.is_as_asked(record["rate"], said))
    read_journals(record, cursors, kept)
    record["ended"] = {name: servers.clock(name) for name in servers.SERVERS}
    kept.keep("json", json.dumps(record, indent=1) + "\n")


def at_its_second(record, program, kept):
    """A run of the second announced benchmark: all is ready before the load begins."""
    timing = timed.go(program.has_load)
    timed.wait_to_read(timing)
    kept.keep("before", program.read())
    done = timed.stay(timing, kept, STILL_SECONDS) if record["expected"] == verdict.STILL else timed.move(record, timing, kept, MOVE_SECONDS)
    program.timing = done["timing"]
    return done


def as_it_comes(record, program, fault, cursors, kept):
    kept.keep("before", program.read())
    record["timing"] = program.wait_for_the_moment()
    if record["expected"] == verdict.STILL:
        time.sleep(STILL_SECONDS)
        return {}
    return move(record, fault, cursors, kept)


def main():
    machine, log, rate, expected = sys.argv[1:5]
    fault, client = ([word if word != "none" else None for word in sys.argv[5:]] + [None, None])[:2]
    if expected not in (verdict.LATE, verdict.ORDINARY, verdict.ABORT, verdict.OPEN, verdict.STILL) or fault not in (None, *faults.KINDS):
        sys.exit(__doc__)
    kept = Kept(log)
    record = begin(machine, rate, expected)
    program = programs.of(machine, client)
    record.update(program=program.kind, fault_asked=fault, beside=servers.beside(machine, client))
    cursors = record["cursors"]
    print(f"{machine} moves from {record['from']} to {record['to']}{f', with {fault}' if fault else ''}", flush=True)
    record.update(at_its_second(record, program, kept) if os.environ.get("GATE") else as_it_comes(record, program, fault, cursors, kept))
    record["expired"] = expected != verdict.STILL and not settle(record, cursors, kept)
    finish(record, program, cursors, kept)


if __name__ == "__main__":
    main()
