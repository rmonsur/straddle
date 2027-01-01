"""How fast a machine's writers wrote, from what each says of itself.

A writer says about every second how fast it wrote since it last spoke. That
holds for all of the time between the two. The rate of a window is the sum over
all writers of what each wrote in it, over its length. The window goes forward
by whole seconds, of the machine's own clock, from the first after the move began.
"""
import bisect
import math

WINDOW = 10


def spells_of(samples, writers):
    """Of each writer: (from, to, MB/s), one after another."""
    spells = []
    for who in map(str, range(writers)):
        own = [(float(match["at"]), float(match["rate"])) for match in samples if match["who"] == who]
        spells.append([(began, ended, rate) for (began, _), (ended, rate) in zip(own, own[1:])])
    return spells


def rate_in(spells, start):
    """Only the spells that reach into the window count, and they are in order."""
    end, wrote = start + WINDOW, 0.0
    for own in spells:
        at = bisect.bisect_right(own, (start,))
        # The one before may reach in.
        at = max(at - 1, 0)
        while at < len(own) and own[at][0] < end:
            began, ended, rate = own[at]
            wrote += max(0.0, min(end, ended) - max(start, began)) * rate
            at += 1
    return wrote / WINDOW


def windows(samples, writers, since, *, last_only=False):
    """The rate in every window that all writers' words cover.

    For a full series, integrate each writer once at whole-second boundaries.
    Subtracting two boundary totals gives the bytes in a window, including
    partial samples at either end. Keep rate_in as the single-window operation.
    """
    spells = spells_of(samples, writers)
    if not all(spells):
        return []
    first = max(math.ceil(since), math.ceil(max(own[0][0] for own in spells)))
    last = math.floor(min(own[-1][1] for own in spells)) - WINDOW
    if last < first:
        return []
    if last_only:
        return [rate_in(spells, last)]
    totals = [0.0] * (last - first + WINDOW + 1)
    for own in spells:
        at, carried = 0, 0.0
        for i, second in enumerate(range(first, last + WINDOW + 1)):
            while own[at][1] < second:
                began, ended, rate = own[at]
                carried += (ended - began) * rate
                at += 1
            began, _, rate = own[at]
            totals[i] += carried + (second - began) * rate
    return [(end - start) / WINDOW for start, end in zip(totals, totals[WINDOW:])]


def tell(before, after, writers):
    """The undisturbed rate, the slowest, and the last."""
    if not before or not after:
        return []
    earlier = windows(before, writers, 0, last_only=True)
    since = windows(after, writers, max(float(match["at"]) for match in before))
    if not earlier or not since:
        return []
    return [f"  all writers together: {earlier[-1]:.0f} MB/s in the {WINDOW} s before, {min(since):.0f} in the slowest {WINDOW} s since, {since[-1]:.0f} in the last"]
