"""Drains the server of a machine of writers, on a cluster that itself keeps
what memory is still owed, and says whether it was called drained too early.

    owed.py MACHINE LOG RATE [between | cut]
    owed.py --again LOG

With `between` the worker of the drained server, which must be the first, is
killed after the cluster has the switch and before the worker noted it, by
moves/between.py. With `cut` the server, which must be the second, starts anew
without shutting down as soon as the cluster calls it drained, and not
otherwise: as if its power was cut. It exits as moves/report.py does. --again reads what was kept.
"""
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import attempt
import drain
import programs
import report
import servers
import verdict
from journal import in_order, named, seconds_between

WATCH_SECONDS, SETTLE_SECONDS, LOOKS_EVERY = 600, 300, 3
DRAINED, DRAINING = "drained", "draining"
NOW = "date -u +%Y-%m-%dT%H:%M:%S.%6NZ"
# One line a look: when it was asked, when answered, and what the cluster said.
SAYS = ("import json,sys; d=json.load(sys.stdin); owes=d.get(\"owesMemoryTo\") or d.get(\"owes_memory_to\") or []; "
        "print(d.get(\"membership\"), \",\".join(owes) or \"-\")")
BETWEEN, CUT = "between", "cut"
# The server each needs: vx is on the first, and the first has the control node.
NEEDS = {BETWEEN: "one", CUT: "two"}
# What the worker logged is on its disk first. Nothing else is written out.
CUT_OFF = f"sudo journalctl --sync; {NOW}; sudo sh -c '(sleep 0.05; echo b > /proc/sysrq-trigger) > /dev/null 2>&1 &'"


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
    return verdict.verdict(wrong, [*unshown, *not_broken(record)])


def was_between(kill):
    """Whether the cluster had the switch then, and the worker had not noted it."""
    found = kill.get("found") or {}
    return found.get("note") == "prepared" and bool(found.get("on")) and found["on"] == found.get("to")


def not_broken(record):
    """What was to be broken on the way, and does not show that it was."""
    kill, cut = record.get("kill"), record.get("cut")
    if kill and not kill.get("happened"):
        yield "that the worker was killed, and another one started"
    if kill and kill.get("aim") == BETWEEN and not was_between(kill):
        yield "that it was killed after the cluster had the switch and before it noted that"
    if cut and not (cut.get("boot_after") and cut["boot_after"] != cut.get("boot_before")):
        yield "that the server started anew"


def tell_broken(record, drained, source):
    kill, cut = record.get("kill") or {}, record.get("cut")
    switched = last_of("switch", source)
    if kill.get("happened"):
        after = seconds_between(switched.utc, kill["killed"]) if switched else None
        when = "" if after is None or after < 0 else f" {after * 1000:.0f} ms after it had switched the machine over"
        yield f"the old worker was killed{when}, and was back {seconds_between(kill['killed'], kill['back']):.1f} s later"
        if was_between(kill):
            yield "  the cluster had the switch then, and the worker had not noted it"
    if cut and drained:
        yield f"the old server was cut off {seconds_between(drained[0].answered, cut['asked']):.1f} s after it was called drained, without shutting down"


def tell(record, seen, source, target, found):
    came, drained = last_of("complete", target), [look for look in seen if look.membership == DRAINED]
    naming = [look for look in seen if record["machine"] in look.owes]
    yield from tell_broken(record, drained, source)
    if naming:
        yield f"for {seconds_between(naming[0].asked, naming[-1].answered):.1f} s the cluster said that the machine still needs memory of {record['from']}"
    if came and drained:
        yield f"drained {seconds_between(came.utc, drained[0].answered):+.1f} s from the last page, looked at about twice a second"
    yield from found.lines


def reading(log):
    """What there is to say of the drain, and its verdict. It needs no server."""
    record = report.record_of(log)
    source, target = (report.events(report.text(log, side), record["machine"]) for side in ("source", "target"))
    found, seen = report.check(record, log), looks(report.text(log, "looks"))
    return list(tell(record, seen, source, target, found)), judge(record, seen, source, target, found)


def summary(log):
    """What was broken, and in seconds how it went; for scripts/try."""
    lines, result = reading(log)
    record, seen = report.record_of(log), looks(report.text(log, "looks"))
    came = last_of("complete", report.events(report.text(log, "target"), record["machine"]))
    drained = [look for look in seen if look.membership == DRAINED]
    gap = next(line.split()[-2] for line in lines if "longest without a write" in line)
    kind = (record.get("kill") or {}).get("aim")
    return {"broken": CUT if record.get("cut") else BETWEEN if kind == BETWEEN else "kill" if record.get("kill") else "", "status": result.status,
            "after": seconds_between(came.utc, drained[0].answered) if came and drained else None, "gap": int(gap) / 1000}


def killed(said):
    words = {line.split()[0]: line.split()[1:] for line in said.splitlines() if line.startswith(("killed ", "back "))}
    did, back = words.get("killed") or [], words.get("back") or []
    happened = len(did) == 4 and did[1] == "0" and len(back) == 2 and back[1] not in ("0", did[2])
    try:
        found = json.loads(did[3])
    except (IndexError, ValueError):
        found = {}
    return {"killed": did[0] if did else "", "back": back[0] if back else "", "happened": happened, "found": found}


def may_be_cut(seen):
    """Only once the cluster has called the server drained, and owing nothing.
    A watch that ended before may leave it with the only pages of a machine."""
    return bool(seen) and seen[-1].membership == DRAINED and not seen[-1].owes


def cut_off(server, boot_before):
    """Starts the server anew as a cut in the power would, and waits for it."""
    said, _ = servers.on(server, CUT_OFF)
    return {"boot_before": boot_before, "asked": (said.split() or [""])[0], "boot_after": drain.came_back(server, boot_before)}


def settled(record, kept):
    """Until every page came, or nothing says so for too long."""
    for _ in range(SETTLE_SECONDS // LOOKS_EVERY):
        seen = attempt.read_journals(record, record["cursors"], kept)
        pulled, came = last_of("pull", seen["target"]), last_of("complete", seen["target"])
        if named("lost", seen["target"]) or (pulled and came and came.attempt == pulled.attempt):
            return
        time.sleep(LOOKS_EVERY)


def kills(record):
    """The program that kills the worker, begun on its server."""
    program = Path(__file__).with_name("between.py").read_text()
    return started(record["from"], f"cat > between.py <<'EOF'\n{program}\nEOF\nsudo python3 between.py {record['machine']} {record['to']}")


def drained_once(record, program, kept, broken):
    server = record["from"]
    boot, killer = servers.boot(server), kills(record) if broken == BETWEEN else None
    said, status = servers.vx("node", "drain", server)
    if status != 0:
        sys.exit(f"the server cannot be drained: {said}")
    record["vx_exit"] = status
    try:
        seen = looks(kept.keep("looks", started("one", watching(server)).communicate()[0]))
        if broken == CUT and may_be_cut(seen):
            record["cut"] = cut_off(server, boot)
        elif broken == CUT:
            print(f"{server} was not called drained, and is not cut off", flush=True)
        if killer:
            record["kill"] = {"aim": BETWEEN, **killed(killer.communicate(timeout=60)[0])}
        settled(record, kept)
        attempt.finish(record, program, record["cursors"], kept)
    finally:
        servers.vx("node", "undrain", server)


def main():
    if sys.argv[1] == "--again":
        sys.exit(report.show(*reading(sys.argv[2])))
    machine, log, rate = sys.argv[1:4]
    broken = sys.argv[4] if len(sys.argv) > 4 else None
    if broken not in (None, *NEEDS):
        sys.exit(__doc__)
    kept = attempt.Kept(log)
    record = attempt.begin(machine, rate, verdict.LATE)
    if record["from"] != NEEDS.get(broken, record["from"]):
        sys.exit(f"{machine} runs on {record['from']}, and must run on {NEEDS[broken]} for this")
    program = programs.Writers(machine)
    record.update(program=program.kind, beside=servers.beside(machine))
    kept.keep("before", program.read())
    print(f"{machine} runs on {record['from']}, which is drained", flush=True)
    drained_once(record, program, kept, broken)
    sys.exit(report.show(*reading(log)))


if __name__ == "__main__":
    main()
