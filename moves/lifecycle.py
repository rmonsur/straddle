"""What a drain has to show beside its move, and a restart of the drained
server beside that. All times are of the clock of that server."""
from journal import in_order, named

# A restart may end the connection that asked for it. Whether there was one is
# for the server's boot to say.
CONNECTION_ENDED = 255


def judge_drain(record, source):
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
    return wrong, [*unshown, *missing]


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
