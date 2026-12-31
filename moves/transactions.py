"""What pgbench says of itself, and whether the database agrees with it.

A transaction in pgbench's log: its connection, its number there, how long it
took in microseconds, which script, and when it ended (seconds, microseconds).
"""
import re
from collections import Counter, defaultdict

from workload import Found

# Nothing may be wrong with the database but the number of what it holds.
ZERO = ("missing", "balances", "malformed", "sizes")
MICRO = 10**6


def number(pattern, text):
    found = re.search(pattern, text, re.M)
    return int(found[1]) if found else None


def finished(out):
    return number(r"^number of transactions actually processed: (\d+)", out)


def check(out, sums, spans):
    """`out` is what pgbench ended with, `sums` what the database made of it."""
    found, done, told = Found(), finished(out), dict(re.findall(r"(\w+) (-?\d+)", sums))
    if done is None or number(r"^exit (\d+)$", out) is None:
        found.unshown.append("how pgbench ended")
        return found
    if number(r"^exit (\d+)$", out) != 0 or number(r"^number of failed transactions: (\d+)", out) != 0:
        found.wrong.append("a connection or a transaction of pgbench failed")
    if set(told) != {"history", *ZERO}:
        found.unshown.append("what the database holds of pgbench's transactions")
        return found
    wrong = [f"{name} {told[name]}" for name in ZERO if told[name] != "0"]
    if wrong:
        found.wrong.append(f"the database does not hold what pgbench was told: {', '.join(wrong)}")
    found.lines += [f"pgbench: {done} transactions finished, {told['history']} in the database, {told['balances']} balances that do not add up", *spans.splitlines()]
    return found


def trips(log):
    """(connection, when it ended, seconds it took) of each transaction."""
    for line in log.splitlines():
        words = line.split()
        if len(words) >= 6 and words[2].isdigit():
            yield int(words[0]), int(words[4]) + int(words[5]) / MICRO, int(words[2]) / MICRO



def each_second(log):
    """How many transactions ended in each second since the first one began."""
    ends = [(ended, ended - took) for _, ended, took in trips(log)]
    began = min((start for _, start in ends), default=0)
    counts = Counter(int(ended - began) for ended, _ in ends)
    return "".join(f"{second} {counts[second]}\n" for second in range(max(counts, default=-1) + 1))


def spans(log, began, after, long):
    """How pgbench did before the moment of the move, and from then on: the
    same span in every arm. The longest a connection waited counts from one
    end to the next, so one that hangs shows although others go on."""
    parts = {"before": [], "since": []}
    gaps, last, seconds = {"before": 0.0, "since": 0.0}, {}, {"before": defaultdict(int), "since": defaultdict(int)}
    for who, ended, took in sorted(trips(log), key=lambda trip: trip[1]):
        at = ended - began
        when = "before" if at < after else "since"
        if at > long:
            continue
        parts[when].append(took)
        gaps[when] = max(gaps[when], ended - last.get(who, ended))
        seconds[when][int(at)] += 1
        last[who] = ended
    lines = []
    for when, first, end in (("before", 0, after), ("since", after, long)):
        took = sorted(parts[when])
        if took:
            each = [seconds[when].get(second, 0) for second in range(int(first), int(end))]
            lines.append(f"  {when} {after:.0f} s: {len(took) / (end - first):.0f} a second, slowest second {min(each)}, {each.count(0)} seconds with none; "
                         f"median {took[len(took) // 2] * 1e3:.1f} ms, 99 % {took[len(took) * 99 // 100] * 1e3:.1f} ms, longest {took[-1] * 1e3:.0f} ms, "
                         f"longest between two of one connection {gaps[when] * 1e3:.0f} ms")
    return "\n".join(lines) + "\n"
