"""Whether a move did what it was to do. Only what the journals, vx and the
machine's own programs show counts: what is not shown is INCOMPLETE."""
from dataclasses import dataclass

import lifecycle
from journal import in_order, named, seconds_between
from record import FORMAT, SERVERS, is_full, lacks, wrong_builds  # noqa: F401 (FORMAT is for the tests)

PASS, EXPECTED_ABORT, INCOMPLETE, FAIL = "PASS", "EXPECTED_ABORT", "INCOMPLETE", "FAIL"
EXITS = {PASS: 0, EXPECTED_ABORT: 0, FAIL: 1, INCOMPLETE: 3}
LATE, ORDINARY, ABORT, HELD_UP = "late", "ordinary", "abort", "held-up"
# No move was asked for; and one whose end nobody said beforehand.
STILL, OPEN = "still", "open"
STAYS = (ABORT, HELD_UP, STILL)
NEVER_CLOSES = "its rounds cannot close"
# What vx ends with when virtax called the move off.
VX_CALLED_OFF = 4
MILLI, MICRO = 10**3, 10**6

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
    shaped = record.get("shaped") or {}
    for server in SERVERS:
        if shaped.get(server) is None:
            unshown.append(f"whether the network of {server} was as asked")
        elif shaped[server] is not True:
            wrong.append(f"the network of {server} was not as asked")
    if is_full(record):
        unshown += [f"what the record should hold: {what}" for what in lacks(record)] or wrong_builds(record, record.get("expected") == LATE)
    return wrong, unshown


def carried(record, source, target):
    """The slowed network must have carried what the workers say they sent, and
    be as slow at the end. A server that started again has forgotten both."""
    if not is_full(record):
        return []
    link = record.get("link") or {}
    forgot = {record["from"]} if record.get("reboot") else set()
    unshown = [f"that the network of {server} stayed as it was asked" for server in SERVERS
               if server not in forgot and (link.get(server) or {}).get("stayed") is not True]
    if forgot or record.get("rate") == "off" or record.get("expected") == STILL:
        return unshown
    before, after = ((link.get(record["from"]) or {}).get(when) for when in ("before", "after"))
    # What was missing at the switch. A worker that starts again asks for all of
    # the memory, and is sent only what it lacks.
    missing = [event.number("bytes") for event in named("pull", target)[:1]]
    told = sum([event.number("sent_bytes") for event in named("round", source)] + missing)
    if before is None or after is None or not 0 < told <= after - before:
        unshown.append("that the slowed network carried the move")
    return unshown


def placement(record, wanted):
    after = record.get("after") or {}
    if not after.get("on"):
        return [], ["where the machine is after the move"]
    if after["on"] != wanted or after.get("phase") != "running":
        return [f"the machine is {after.get('phase')} on {after['on']}, and should run on {wanted}"], []
    return [], []


def contradictions(source, target):
    """What no move may show, however it is to end. The journals are read from
    just before the move, so another attempt's would be of this machine too."""
    wrong = []
    if named("lost", source) or named("lost", target):
        wrong.append("pages of the machine are lost")
    if named("cancel", target) or named("unwanted", source):
        wrong.append("the machine left before all of its pages came")
    return wrong


def times(record, source, target):
    """Whether all that the journals say is of the time of this move, and the
    last round came before what ended the rounds."""
    unshown = []
    for server, side in ((record.get("from"), source), (record.get("to"), target)):
        began, ended = ((record.get(when) or {}).get(server) for when in ("began", "ended"))
        until = [ended] if is_full(record) else []
        if not in_order(began, *until) or not all(in_order(began, event.utc, *until) for event in side):
            unshown.append(f"that all the journal of {server} says is of this move")
    rounds, ends = named("round", source), [*named("switch", source), *named("abort", source)]
    if rounds and ends and not in_order(rounds[0].utc, ends[-1].utc) or len(ends) == 1 and rounds and not in_order(rounds[-1].utc, ends[0].utc):
        unshown.append("that the rounds came before what ended them")
    return unshown


def switch_of(record, source):
    """The one switch, which must be to the server the machine was sent to."""
    switched = named("switch", source)
    if len(switched) != 1:
        return None, [], ["one switch of the machine in the old server's journal"]
    if switched[0].fields.get("to") != record["to"]:
        return switched[0], [f"the old server's switch was to {switched[0].fields.get('to')}, not {record['to']}"], []
    return switched[0], [], []


def judge_late(record, source, target):
    switch, wrong, unshown = switch_of(record, source)
    attempt = switch.attempt if switch else None
    if switch and not attempt:
        unshown.append("which attempt the journals speak of")
    if named("abort", source):
        wrong.append("the move was called off")
    pulls, came, released = ([event for event in named(name, side) if event.attempt == attempt]
                             for name, side in (("pull", target), ("complete", target), ("release", source)))
    ran = runs_of(record, target, attempt)
    if any(event.fields.get("from") != record["from"] for event in pulls):
        wrong.append("the new server asked another server for the pages than the old one")
    if not named("pull", target) and switch and named("run", target):
        wrong.append("the move went the ordinary way, with no late pages")
    elif not pulls:
        unshown.append("that pages followed")
    for found, what in ((ran, "that the machine ran on the new server"), (came, "that every page came"),
                        (released, "that the old server gave the machine's memory back")):
        if not found:
            unshown.append(what)
    if pulls and ran and came and not in_order(pulls[0].utc, ran[0].utc, came[-1].utc):
        unshown.append("that the machine ran before its last page came, and after the first was asked for")
    if switch and released and not in_order(switch.utc, released[-1].utc):
        unshown.append("that the old server gave the memory back after the switch")
    return wrong, [*unshown, *lifecycle.fault(record, source, target)]


def between(record, source, target):
    """The order of steps on two servers, as far as their clocks can tell. The
    old server says what the switch did once it has heard that the machine
    runs; so the machine ran since it was held still, and before that line."""
    if not is_full(record) or lacks(record):
        return []
    error, unshown = clocks_error(record), []
    switched, released, came = (named(name, side) for name, side in (("switch", source), ("release", source), ("complete", target)))
    ran = [event for event in named("run", target) if event.fields.get("restored") == "true"]
    if switched and ran:
        held = switched[0].number("held_us") / MICRO
        if not -held - error <= seconds_between(switched[0].utc, ran[0].utc) <= error:
            unshown.append("that the machine ran on the new server at the time of the switch")
    if released and came and seconds_between(came[-1].utc, released[-1].utc) < -error:
        unshown.append("that the old server gave the memory back only once the last page had come")
    return unshown


def clocks_error(record):
    """How far the clocks of both servers may be apart, in seconds."""
    return sum(record["clocks"][server] for server in SERVERS) / MILLI


def runs_of(record, target, attempt):
    """The lines that say the machine was carried on here. A worker that is
    asked again says once more that it runs, but not that it restored it."""
    ran = [event for event in named("run", target) if event.fields.get("restored") == "true"]
    if is_full(record) and attempt:
        return [event for event in ran if event.attempt == attempt]
    return [event for event in ran if event.attempt in (None, attempt)]


def judge_ordinary(record, source, target):
    switch, wrong, unshown = switch_of(record, source)
    if named("abort", source):
        wrong.append("the move was called off")
    if named("pull", target) or named("complete", target) or named("release", source):
        wrong.append("the move left pages to follow")
    ran = [event for event in named("run", target) if event.fields.get("restored") == "true"]
    # virtax as released names no attempt there, so there may be only one.
    if len(ran) != 1 or ran[0].attempt not in (None, switch.attempt if switch else None):
        unshown.append("that the machine ran on the new server, once and by this move")
    return wrong, unshown


def judge_abort(record, source, target, attempts_at_most=1):
    wrong, unshown = [], []
    if any(named(name, side) for name, side in (("switch", source), ("release", source), ("run", target), ("pull", target), ("complete", target))):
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
    wrong, unshown = judge_abort(record, source, target, attempts_at_most=len(source))
    drain = record.get("drain")
    if drain is None:
        unshown.append("how the drain went")
    elif drain.get("drained"):
        wrong.append("the server was drained")
    return wrong, unshown


def judge_still(record, source, target):
    """The run beside the moves, in which nothing is asked of the machine."""
    return (["the machine was moved, or was to be"] if source or target else []), []


def ended_as(record, source, target):
    """How a move ended of which nobody had said how it was to end."""
    if named("abort", source):
        return ABORT
    return LATE if named("pull", target) or named("complete", target) else ORDINARY


def ending(record):
    """What vx said of the move. One that was only cut short says nothing."""
    expected, status = record["expected"], record.get("vx_exit")
    if expected == STILL:
        return [], []
    if status is None:
        return [], ["how vx ended: it did not in time"]
    if expected == ABORT:
        if status == 0:
            return ["vx says that the move was made"], []
        return [], [] if status == VX_CALLED_OFF else [f"that vx called the move off: it ended with {status}"]
    return (["vx did not do what it was asked"], []) if status != 0 else ([], [])


JUDGES = {LATE: judge_late, ORDINARY: judge_ordinary, ABORT: judge_abort, HELD_UP: judge_held_up, STILL: judge_still}


def judge(record, source, target, workload, hook=""):
    """The verdict on one move, whose expected end is in the record."""
    expected = record.get("expected")
    if expected not in JUDGES or not record.get("machine") or {record.get("from"), record.get("to")} != set(SERVERS):
        return Verdict(INCOMPLETE, ("which machine was to move from where to where, and how that was to end",))
    timing = times(record, source, target)
    parts = [setup(record), (contradictions(source, target), [*carried(record, source, target), *timing, *([] if timing else between(record, source, target))]),
             JUDGES[expected](record, source, target),
             placement(record, record.get("from") if expected in STAYS else record.get("to")), ending(record),
             ([], []) if expected in STAYS else lifecycle.judge_drain(record, source, hook), (workload.wrong, workload.unshown)]
    wrong, unshown = ([reason for part in parts for reason in part[side]] for side in (0, 1))
    if record.get("expired") is not False:
        unshown.append("how the move ended: the wait for it was over")
    if not source and expected != STILL:
        unshown.append("anything of the move in the old server's journal")
    return verdict(wrong, unshown, EXPECTED_ABORT if expected in (ABORT, HELD_UP) else PASS)
