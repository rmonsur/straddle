"""What has to show beside a move: a fault on its way, a drain, and a restart of
the drained server. All times of one of these are of one server's clock."""
import re

from journal import in_order, named, stamp
from record import is_full

# A restart may end the connection that asked for it. Whether there was one is
# for the server's boot to say.
CONNECTION_ENDED = 255
# What the server says each second while it waits.
HELD_FOR = "still needs pages from here"


def did(record, asked):
    """What was read of the fault, and not what the record says follows from it."""
    kind, processes = asked["kind"], asked.get("process") or []
    on = {"cut": "two", "restart-target": record["to"], "restart-source": record["from"]}.get(kind)
    if asked.get("status") != 0 or asked["on"] != on:
        return False
    if kind == "cut":
        return any(number(said) > 0 for said in asked.get("dropped") or [])
    return len(processes) == 2 and processes[0] != processes[1] and all(number(said) > 0 for said in processes)


def number(said):
    return int(said) if str(said).isdigit() else 0


def fault(record, source, target):
    """A fault that was asked for must have happened while pages still came. Its
    times and the journal it is held against are of one server's clock."""
    asked, wanted = record.get("fault"), record.get("fault_asked")
    if asked is None and not wanted:
        return []
    asked = asked or {}
    kind = asked.get("kind") or wanted or "of a kind that is not known"
    if asked.get("happened") is not True or not asked.get("on") or not asked.get("kind") or (wanted and asked["kind"] != wanted):
        return [f"that the fault happened: {kind}{': ' + asked['why'] if asked.get('why') else ''}"]
    if is_full(record) and not did(record, asked):
        return [f"that the fault did what it is for: {kind}"]
    is_source = asked["on"] == record["from"]
    first, last = (named("switch", source), named("release", source)) if is_source else (named("run", target), named("complete", target))
    if not first or not last or not in_order(first[0].utc, asked.get("began"), last[-1].utc):
        return [f"that pages still came when the fault happened: {kind}"]
    if is_full(record) and (asked.get("pending") is not True or not in_order(asked["began"], asked.get("ended"))):
        return [f"that pages were still to come just before the fault, and when it ended: {kind}"]
    return []


def judge_drain(record, source, hook):
    drain, reboot = record.get("drain"), record.get("reboot")
    if drain is None and reboot is None and not record.get("reboot_asked"):
        return [], []
    switched, released = (([event.utc for event in named(name, source)] or [""]) for name in ("switch", "release"))
    unshown = []
    if not (drain or {}).get("drained"):
        unshown.append("that virtax called the server drained")
    elif not in_order(switched[0], drain["drained"]):
        unshown.append("that virtax called the server drained after the machine had left")
    if reboot is None:
        return [], [*unshown, *(["that the server started again"] if record.get("reboot_asked") else [])]
    wrong, missing = judge_reboot(reboot, (drain or {}).get("drained"), released[-1])
    return wrong, [*unshown, *missing, *(waits(record, reboot, hook) if is_full(record) else [])]


def waits(record, reboot, hook):
    """The server's own lines must be those the record tells of, and be read
    from where the boot that ended was."""
    lines = [line for line in hook.splitlines() if line.strip()]
    unshown = []
    if not lines or not all(HELD_FOR in line for line in lines) or [stamp(line) for line in lines] != reboot.get("waited"):
        unshown.append("the lines in which the server says that it waits")
    read_in = re.search(r"\bb=([0-9a-f]{32})\b", str((record.get("cursors") or {}).get("source")))
    if not read_in or read_in[1] != str(reboot.get("boot_before")).replace("-", ""):
        unshown.append("that these are of the boot that ended")
    return unshown


def judge_reboot(reboot, drained, released):
    wrong, unshown = [], []
    if reboot.get("status") not in (0, CONNECTION_ENDED):
        wrong.append("the restart of the server could not be asked for")
    before, after = reboot.get("boot_before"), reboot.get("boot_after")
    if not before or not after or before == after:
        unshown.append("that the server started again")
    waited = reboot.get("waited") or []
    if not waited:
        unshown.append("that the server waited for the last pages")
    elif not in_order(drained, reboot.get("asked"), waited[0], released, reboot.get("went_down")):
        unshown.append("that it went down only once the last page had gone")
    if not in_order(*waited, reboot.get("went_down"), reboot.get("came_up")):
        unshown.append("that it was up again after it had gone down")
    if reboot.get("alive") is not True:
        unshown.append("that its worker is back")
    return wrong, unshown
