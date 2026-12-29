"""Whether a move did what it was to do. Only what the journals, vx and the
machine's own programs show counts: what is not shown is INCOMPLETE."""
from dataclasses import dataclass

from journal import named

PASS, EXPECTED_ABORT, INCOMPLETE, FAIL = "PASS", "EXPECTED_ABORT", "INCOMPLETE", "FAIL"
CONNECTION_ENDED = 255
EXITS = {PASS: 0, EXPECTED_ABORT: 0, FAIL: 1, INCOMPLETE: 3}
LATE, ORDINARY, ABORT, HELD_UP = "late", "ordinary", "abort", "held-up"
STAYS = (ABORT, HELD_UP)
NEVER_CLOSES = "its rounds cannot close"


@dataclass(frozen=True)
class Verdict:
    status: str
    reasons: tuple = ()

    @property
    def exit(self):
        return EXITS[self.status]


def verdict(wrong, unshown, good=PASS):
    if wrong:
        return Verdict(FAIL, tuple(wrong))
    return Verdict(INCOMPLETE, tuple(unshown)) if unshown else Verdict(good)


def setup(record):
    """What went wrong before the move, and what is not known of it."""
    wrong, unshown = [], []
    for server, is_slowed in sorted((record.get("shaped") or {"both servers": None}).items()):
        if is_slowed is None:
            unshown.append(f"whether the network of {server} was as asked")
        elif not is_slowed:
            wrong.append(f"the network of {server} was not as asked")
    if not record.get("machine") or record.get("from") == record.get("to") or not record.get("from"):
        wrong.append("the machine was on no known server before the move")
    return wrong, unshown


def placement(record, wanted):
    after = record.get("after") or {}
    if not after.get("on"):
        return [], ["where the machine is after the move"]
    if after["on"] != wanted or after.get("phase") != "running":
        return [f"the machine is {after.get('phase')} on {after['on']}, and should run on {wanted}"], []
    return [], []


def of_attempt(events, attempt):
    """Another attempt's events say nothing of this one."""
    return [event for event in events if event.attempt in (None, attempt)]


def fault(record, source, target):
    """A fault that was asked for must have happened while pages still came. Its
    times and the journal it is held against are of one server's clock."""
    asked = record.get("fault")
    if not asked:
        return []
    if not asked.get("happened"):
        return [f"that the fault happened: {asked['kind']}"]
    is_source = asked["on"] == record["from"]
    first, last = (named("switch", source), named("release", source)) if is_source else (named("run", target), named("complete", target))
    if not first or not last or not first[0].utc < asked["began"] < last[-1].utc:
        return [f"that pages still came when the fault happened: {asked['kind']}"]
    return []


def judge_late(record, source, target):
    wrong, unshown = [], []
    switched = named("switch", source)
    attempt = switched[0].attempt if len(switched) == 1 else None
    if len(switched) != 1:
        unshown.append("one switch of the machine in the old server's journal")
    elif not attempt:
        unshown.append("which attempt the journals speak of")
    ours, theirs = of_attempt(source, attempt), of_attempt(target, attempt)
    if named("lost", ours) or named("lost", theirs):
        wrong.append("pages of the machine are lost")
    if named("cancel", theirs) or named("unwanted", ours):
        wrong.append("the machine left before all of its pages came")
    if named("abort", ours):
        wrong.append("the move was called off")
    if not named("pull", theirs):
        if switched and named("run", theirs):
            wrong.append("the move went the ordinary way, with no late pages")
        else:
            unshown.append("that pages followed")
    ran, came = named("run", theirs), [event for event in named("complete", theirs) if event.attempt == attempt]
    if not ran:
        unshown.append("that the machine ran on the new server")
    if not came:
        unshown.append("that every page came")
    if ran and came and not ran[0].utc < came[-1].utc:
        wrong.append("the last page came before the machine ran")
    if not [event for event in named("release", ours) if event.attempt == attempt]:
        unshown.append("that the old server gave the machine's memory back")
    return wrong, [*unshown, *fault(record, ours, theirs)]


def judge_ordinary(source, target):
    wrong, unshown = [], []
    if named("abort", source):
        wrong.append("the move was called off")
    if named("pull", target):
        wrong.append("the move left pages to follow")
    if len(named("switch", source)) != 1:
        unshown.append("one switch of the machine in the old server's journal")
    if not named("run", target):
        unshown.append("that the machine ran on the new server")
    return wrong, unshown


def judge_abort(source, target, attempts_at_most=1):
    wrong, unshown = [], []
    if named("switch", source) or named("run", target) or named("pull", target):
        wrong.append("the move that was to be called off went on")
    aborted = named("abort", source)
    if any(NEVER_CLOSES not in event.text for event in aborted):
        wrong.append("the move was called off for another reason")
    if not aborted:
        unshown.append("that the move was called off")
    if len({event.position for event in [*aborted, *named("round", source)]}) > attempts_at_most:
        unshown.append("which attempt the old server's journal speaks of")
    return wrong, unshown


def judge_held_up(record, source, target):
    """A drain that never ends: move after move is called off."""
    wrong, unshown = judge_abort(source, target, attempts_at_most=len(source))
    if (record.get("drain") or {}).get("drained"):
        wrong.append("the server was drained")
    return wrong, unshown


def judge_drain(record, source):
    """What a drain has to show beside its move, and a restart of the drained
    server beside that. All times are of the clock of that server."""
    drain, reboot = record.get("drain"), record.get("reboot")
    if not drain or record["expected"] in STAYS:
        return [], []
    wrong, unshown = [], []
    if not drain.get("drained"):
        unshown.append("that virtax called the server drained")
    if reboot is None:
        return wrong, unshown
    released = [event.utc for event in named("release", source)]
    # The restart may end the connection that asked for it. Whether there was
    # one is for the server's boot to say.
    if reboot.get("status") not in (0, CONNECTION_ENDED):
        wrong.append("the restart of the server could not be asked for")
    if not reboot.get("boot_after") or reboot["boot_after"] == reboot.get("boot_before"):
        unshown.append("that the server started again")
    if not reboot.get("waited"):
        unshown.append("that the server waited for the last pages")
    elif not released or not reboot["asked"] <= reboot["waited"][0] < released[-1] < reboot.get("went_down", ""):
        unshown.append("that it went down only once the last page had gone")
    if not reboot.get("alive"):
        unshown.append("that its worker is back")
    return wrong, unshown


def judge(record, source, target, workload):
    """The verdict on one move, whose expected end is in the record."""
    expected = record["expected"]
    wrong, unshown = setup(record)
    judged = {LATE: lambda: judge_late(record, source, target), ORDINARY: lambda: judge_ordinary(source, target),
              ABORT: lambda: judge_abort(source, target),
              HELD_UP: lambda: judge_held_up(record, source, target)}[expected]()
    placed = placement(record, record.get("from") if expected in STAYS else record.get("to"))
    if expected not in STAYS and record.get("vx_exit") != 0:
        wrong.append("vx did not do what it was asked")
    if record.get("expired"):
        unshown.append("how the move ended: the wait for it was over")
    if not source:
        unshown.append("anything of the move in the old server's journal")
    drained = judge_drain(record, source)
    wrong = [*wrong, *judged[0], *placed[0], *drained[0], *workload.wrong]
    unshown = [*unshown, *judged[1], *placed[1], *drained[1], *workload.unshown]
    return verdict(wrong, unshown, EXPECTED_ABORT if expected in STAYS else PASS)
