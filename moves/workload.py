"""What the programs in a moved machine say, and whether it went on and kept
what it had. Each check gives what is wrong, and what is not shown."""
import re
from dataclasses import dataclass, field

import rates

SAID = re.compile(r"(?P<at>\d+\.\d+) boot (?P<boot>\S+) run (?P<run>\w+) writer (?P<who>\d+) turn (?P<turn>\d+) "
                  r"(?P<rate>\d+) MB/s longest (?P<longest>\d+) ms checked (?P<checked>\d+) GiB bad (?P<bad>\d+)$")
# The turn that runs when all pages are there began before: the one after it is
# the first that reads all of a writer's memory since, and ends with the next.
WHOLE_SWEEP = 2


@dataclass
class Found:
    wrong: list = field(default_factory=list)
    unshown: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    measurements: dict = field(default_factory=dict)


def said(text):
    return [match for line in text.splitlines() if (match := SAID.match(line.strip()))]


def latest(samples):
    return {match["who"]: match for match in samples}


def swept(settled, after, writers):
    """Whether each writer has read all of its memory since `settled`."""
    return swept_samples(said(settled), said(after), writers)


def swept_samples(settled, after, writers):
    then, now = latest(settled), latest(after)
    wanted = {str(who) for who in range(writers)}
    return wanted <= set(then) and wanted <= set(now) and all(
        int(now[who]["turn"]) >= int(then[who]["turn"]) + WHOLE_SWEEP for who in wanted)


def one_after_another(samples, writers):
    """Whether each writer's readings go forward, within each and from one to the next."""
    for who in map(str, range(writers)):
        ends = [[match for match in matches if match["who"] == who] for matches in samples]
        told = [(float(match["at"]), int(match["turn"]), int(match["checked"])) for match in (found[-1] for found in ends if found)]
        within = [[(float(match["at"]), int(match["turn"]), int(match["checked"])) for match in found] for found in ends]
        if any(before[0] >= after[0] or before[1:] > after[1:] or before[2] > after[2]
               for row in (told, *within) for before, after in zip(row, row[1:])):
            return False
    return True


def check_writers(before, settled, after, writers):
    """`settled` was read once the last page had come, `after` some time later."""
    readings = (before, settled, after)
    samples = dict(zip(("before", "settled", "after"), map(said, readings)))
    found = check_samples(samples, writers, any("BAD" in text for text in readings))
    found.lines.extend(rates.tell(samples["before"], samples["after"], writers))
    return found


def check_samples(samples, writers, bad):
    found = Found()
    wanted = {str(who) for who in range(writers)}
    for when, matches in samples.items():
        silent = sorted(wanted - set(latest(matches)))
        if silent:
            found.unshown.append(f"writers {', '.join(silent)} said nothing {when}")
    who_ran = {(match["boot"], match["run"]) for matches in samples.values() for match in matches}
    if len(who_ran) > 1:
        found.wrong.append("the machine or its writers started again")
    if bad or any(int(m["bad"]) for ms in samples.values() for m in ms):
        found.wrong.append("a writer found a page that is not as it left it")
    if found.unshown or found.wrong:
        return found
    if not swept_samples(samples["settled"], samples["after"], writers):
        found.unshown.append("not every writer has read all of its memory since the last page came")
    if not one_after_another(samples.values(), writers):
        found.unshown.append("that the writers' three readings were made one after another")
    told = max(float(match["at"]) for match in samples["before"])
    since = [match for match in samples["after"] if float(match["at"]) > told]
    checked = sum(int(match["checked"]) for match in latest(samples["after"]).values())
    earlier = sum(int(match["checked"]) for match in latest(samples["before"]).values())
    if since:
        boot, run = next(iter(who_ran))
        gap = max(int(match["longest"]) for match in since)
        found.measurements = {"gap_ms": gap, "guest": [boot[:8], run]}
        found.lines += [f"writers: {checked - earlier} GiB read back since the move began, {checked} in all, no page wrong",
                        f"  longest without a write {gap} ms",
                        f"  the machine's boot {boot[:8]} and its writers' run {run} are the same as before"]
    return found


ORDER = re.compile(r"^(\d+) (\d+)$", re.M)
ANSWER = re.compile(r"^Time: ([\d.]+) ms", re.M)
OTHER_BREAKS = re.compile(r"[\r\v\f\x1c-\x1e\x85\u2028\u2029]")


def lines_of(text):
    """Keep splitlines semantics for transcripts from other terminals."""
    return "\n".join(text.splitlines()) if OTHER_BREAKS.search(text) else text


def orders_of(text):
    """The confirmed orders, by the database's process that confirmed them."""
    return [(int(order), pid) for order, pid in ORDER.findall(lines_of(text))]


def session_of(text):
    found = re.search(r"^session (\d+) (\S+)$", text, re.M)
    return (found[1], found[2]) if found else None


def answers(text):
    return list(map(float, ANSWER.findall(lines_of(text))))


def told_of(when, took):
    """Report an already sorted sample of response times."""
    took = took or [0.0]
    return (f"  {when}: {len(took)} answers, median {took[len(took) // 2]:.1f} ms, "
            f"99 % within {took[len(took) * 99 // 100]:.0f} ms, longest {took[-1]:.0f} ms")


def check_orders(before, settled, after, kept):
    """What the client was told is kept, against what the database has. The
    last line of a reading may be half written, so it is left out."""
    found = Found()
    before, settled, after = (text.rpartition("\n")[0] for text in (before, settled, after))
    if not after.startswith(settled) or not settled.startswith(before) or not before:
        found.wrong.append("the client's earlier answers are not all there")
        return found
    # The three readings are prefixes of one transcript. Parse only new lines.
    # A prefix ending inside a line must still be interpreted on its own.
    session = session_of(after)
    if settled.startswith(before + "\n") and after.startswith(settled + "\n"):
        middle, tail = settled[len(before):], after[len(settled):]
        orders = orders_of(before)
        initial = len(orders)
        orders.extend(orders_of(middle))
        at_rest = len(orders)
        orders.extend(orders_of(tail))
        later = after[len(before):]
    else:
        orders = orders_of(after)
        initial, at_rest = len(orders_of(before)), len(orders_of(settled))
        later = None
    has = {int(line) for line in kept.splitlines() if line.isdigit()}
    if not has or not orders:
        found.unshown.append("the orders of the client or of the database could not be read")
        return found
    lost = [order for order, _ in orders if order not in has]
    if any(after != before + 1 for (before, _), (after, _) in zip(orders, orders[1:])):
        found.wrong.append("the client's orders do not follow each other")
    if initial >= at_rest:
        found.unshown.append("no order was confirmed during the move")
    if lost:
        found.wrong.append(f"{len(lost)} confirmed orders are not in the database")
    if "LOST" in after or "ERROR" in after or len({process for _, process in orders}) > 1:
        found.wrong.append("the client's connection ended")
    if session is None or session_of(kept) is None:
        found.unshown.append("the client's connection is not named")
    elif session != session_of(kept) or session[0] != orders[-1][1]:
        found.wrong.append("the client's connection is another one than before")
    since = len(orders) - at_rest
    if since <= 0:
        found.unshown.append("no order was confirmed since the move ended")
    earlier = sorted(answers(before))
    times = sorted(answers(later) if later is not None else answers(after)[len(earlier):])
    if times:
        found.measurements = {"confirmed": len(orders), "new": len(orders) - initial,
                              "p99": round(times[-(-len(times) * 99 // 100) - 1], 3), "max_ms": times[-1], "exported": len(has)}
    found.lines += [f"client: {len(orders)} orders confirmed over one connection, {len(lost)} of them lost",
                    told_of("before the move", earlier), told_of("from its start on", times),
                    f"  {since} orders since the move ended"]
    return found
