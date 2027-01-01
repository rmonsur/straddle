"""Drains the server of a machine of writers, on a cluster that itself keeps
what memory is still owed, and says whether it was called drained too early.

    owed.py MACHINE LOG RATE [KILL_MS]
    owed.py --again LOG

KILL_MS kills the worker of the drained server that many milliseconds after it
says that the machine is held still for the switch: around the moment the switch
is agreed. It exits as moves/report.py does. --again reads what was kept.
"""
import json
import subprocess
import sys
import time
from dataclasses import dataclass

import attempt
import programs
import report
import servers
import verdict
from journal import in_order, named, seconds_between

WATCH_SECONDS, SETTLE_SECONDS, LOOKS_EVERY = 600, 300, 3
HELD_STILL = "it is held still for the switch"
DRAINED, DRAINING = "drained", "draining"
NOW = "date -u +%Y-%m-%dT%H:%M:%S.%6NZ"
# One line a look: when it was asked, when answered, and what the cluster said.
SAYS = ("import json,sys; d=json.load(sys.stdin); owes=d.get(\"owesMemoryTo\") or d.get(\"owes_memory_to\") or []; "
        "print(d.get(\"membership\"), \",\".join(owes) or \"-\")")
KILL = """
import datetime, subprocess, sys, time
machine, words, after, cursor = sys.argv[1], sys.argv[2], float(sys.argv[3]) / 1000, sys.argv[4]
def now(): return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
def process(): return subprocess.run(["systemctl", "show", "virtax-worker", "-p", "MainPID", "--value"], capture_output=True, text=True).stdout.strip()
was = process()
told = subprocess.Popen(["journalctl", "-u", "virtax-worker", "--after-cursor", cursor, "-f", "-o", "cat"], stdout=subprocess.PIPE, text=True)
for line in told.stdout:
    if machine in line and words in line:
        time.sleep(after)
        killed = subprocess.run(["kill", "-9", was]).returncode
        print("killed", now(), killed, was, flush=True)
        break
told.kill()
for _ in range(300):
    if process() not in ("0", "", was): break
    time.sleep(0.1)
print("back", now(), process(), flush=True)
"""


@dataclass(frozen=True)
class Look:
    asked: str
    answered: str
    membership: str
    owes: tuple


def looks(text):
    """What the cluster said of the drained server, look after look."""
    found = []
    for line in text.splitlines():
        words = line.split()
        if len(words) == 4:
            found.append(Look(words[0], words[1], words[2], () if words[3] == "-" else tuple(words[3].split(","))))
    return found


def watching(server):
    """Runs on the first server, so that no connection is in between."""
    once = f"a=$({NOW}); s=$(~/.local/bin/vx node get {server} --json | python3 -c '{SAYS}'); echo \"$a $({NOW}) $s\""
    return (f"export VIRTAX_API=$(hostname -I | tr ' ' '\\n' | grep '^10.128' | grep -v '\\.250$' | head -1) VIRTAX_API_KEY=$(cat .vx-key); "
            f"end=$((SECONDS+{WATCH_SECONDS})); while [ $SECONDS -lt $end ]; do {once}; "
            f"case \"$s\" in '{DRAINED} '*) break;; esac; sleep 0.3; done")


def started(server, command):
    return subprocess.Popen(["scripts/dev", "run", command], stdout=subprocess.PIPE, text=True,
                            env={**attempt.os.environ, "STRADDLE_SERVER": servers.SERVERS[server]})


def last_of(name, side):
    return (named(name, side) or [None])[-1]


def judge(record, seen, source, target, found):
    """Wrong is a server that was called drained while pages still came."""
    wrong, unshown = verdict.setup(record)
    more, missing = verdict.placement(record, record["to"])
    wrong, unshown = [*wrong, *more, *found.wrong], [*unshown, *missing, *found.unshown]
    if named("lost", source) or named("lost", target):
        wrong.append("pages of the machine are lost")
    pulled, came = last_of("pull", target), last_of("complete", target)
    if not pulled or not came or came.attempt != pulled.attempt:
        return verdict.verdict(wrong, [*unshown, "that pages came late, and all of them"])
    drained = [look for look in seen if look.membership == DRAINED]
    if not drained:
        unshown.append("that the cluster called the server drained")
    elif seconds_between(came.utc, drained[0].answered) < 0:
        wrong.append(f"the server was called drained {seconds_between(drained[0].answered, came.utc):.1f} s before the last page had come")
    if not any(look.membership == DRAINING and record["machine"] in look.owes and in_order(pulled.utc, look.asked, came.utc) for look in seen):
        unshown.append("that the cluster named the machine while its pages still came")
    if record.get("kill") and not record["kill"].get("happened"):
        unshown.append("that the worker was killed, and another one started")
    return verdict.verdict(wrong, unshown)


def tell(record, seen, target, found):
    came, drained = last_of("complete", target), [look for look in seen if look.membership == DRAINED]
    naming = [look for look in seen if record["machine"] in look.owes]
    kill = record.get("kill") or {}
    if kill.get("happened"):
        runs = last_of("run", target)
        when = "before" if runs and in_order(kill["killed"], runs.utc) else "after"
        yield f"the old worker was killed {kill['after_ms']} ms after the machine was held still, {when} it ran there, and was back {seconds_between(kill['killed'], kill['back']):.1f} s later"
    if naming:
        yield f"for {seconds_between(naming[0].asked, naming[-1].answered):.1f} s the cluster said that the machine still needs memory of {record['from']}"
    if came and drained:
        yield f"drained {seconds_between(came.utc, drained[0].answered):+.1f} s from the last page, looked at about twice a second"
    yield from found.lines


def report_on(log):
    record = report.record_of(log)
    source, target = (report.events(report.text(log, side), record["machine"]) for side in ("source", "target"))
    found, seen = report.check(record, log), looks(report.text(log, "looks"))
    result = judge(record, seen, source, target, found)
    print("\n".join([*tell(record, seen, target, found), result.status, *(f"  {why}" for why in result.reasons)]))
    return result.exit


def killed(said, after_ms):
    words = {line.split()[0]: line.split()[1:] for line in said.splitlines() if line.startswith(("killed ", "back "))}
    did, back = words.get("killed") or [], words.get("back") or []
    happened = len(did) == 3 and did[1] == "0" and len(back) == 2 and back[1] not in ("0", did[2])
    return {"after_ms": after_ms, "killed": did[0] if did else "", "back": back[0] if back else "", "happened": happened}


def settled(record, kept):
    """Until every page came, or nothing says so for too long."""
    for _ in range(SETTLE_SECONDS // LOOKS_EVERY):
        seen = attempt.read_journals(record, record["cursors"], kept)
        pulled, came = last_of("pull", seen["target"]), last_of("complete", seen["target"])
        if named("lost", seen["target"]) or (pulled and came and came.attempt == pulled.attempt):
            return
        time.sleep(LOOKS_EVERY)


def drained_once(record, program, kept, after_ms):
    server, killer = record["from"], None
    if after_ms is not None:
        words = " ".join(f"'{word}'" for word in (record["machine"], HELD_STILL, after_ms, record["cursors"]["source"]))
        killer = started(server, f"sudo python3 -c '{KILL.replace(chr(39), chr(34))}' {words}")
    said, status = servers.vx("node", "drain", server)
    if status != 0:
        sys.exit(f"the server cannot be drained: {said}")
    record["vx_exit"] = status
    try:
        kept.keep("looks", started("one", watching(server)).communicate()[0])
        if killer:
            record["kill"] = killed(killer.communicate(timeout=60)[0], after_ms)
        settled(record, kept)
        attempt.finish(record, program, record["cursors"], kept)
    finally:
        servers.vx("node", "undrain", server)


def main():
    if sys.argv[1] == "--again":
        sys.exit(report_on(sys.argv[2]))
    machine, log, rate = sys.argv[1:4]
    after_ms = int(sys.argv[4]) if len(sys.argv) > 4 else None
    kept = attempt.Kept(log)
    record = attempt.begin(machine, rate, verdict.LATE)
    program = programs.Writers(machine)
    record.update(program=program.kind, beside=servers.beside(machine))
    kept.keep("before", program.read())
    print(f"{machine} runs on {record['from']}, which is drained", flush=True)
    drained_once(record, program, kept, after_ms)
    sys.exit(report_on(log))


if __name__ == "__main__":
    main()
