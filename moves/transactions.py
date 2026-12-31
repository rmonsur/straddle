"""What pgbench says of itself, and whether the database agrees with it.

A transaction in pgbench's log: its connection, its number there, how long it
took in microseconds, which script, and when it ended (seconds, microseconds).
"""
import re
from collections import Counter, defaultdict

from workload import Found

# Nothing may be wrong with the database but the number of what it holds.
ZERO = ("missing", "balances", "malformed", "sizes")
SUMS = re.compile("[|]".join(rf"{name} (?P<{name}>-?\d+)" for name in ("history", *ZERO)))
# The two lines of `spans`, and nothing else.
SPAN = re.compile(r"  (?P<when>before|since) (?P<second>\d+) s: (?P<rate>\d+) a second, slowest second (?P<slowest>\d+), (?P<without>\d+) seconds with none; "
                  r"median (?P<median>[\d.]+) ms, 99 % (?P<p99>[\d.]+) ms, longest (?P<longest>\d+) ms, longest between two of one connection (?P<between>\d+) ms")
MICRO = 10**6


def number(pattern, text):
    """What is said once. Said twice, it says nothing."""
    found = re.findall(pattern, text, re.M)
    return int(found[0]) if len(found) == 1 else None


def finished(out):
    return number(r"^number of transactions actually processed: (\d+)", out)


def summary(spans):
    """What `spans` says before and since the second of the plan, or nothing where it is not whole."""
    lines = [SPAN.fullmatch(line) for line in spans.splitlines()]
    if not all(lines) or [line["when"] for line in lines] != ["before", "since"]:
        return {}
    return {line["when"]: {name: float(said) for name, said in line.groupdict().items() if name != "when"} for line in lines}


def counted(seconds):
    """All transactions of a count for each second, or None where a second is not there."""
    rows = [re.fullmatch(r"(\d+) (\d+)", line) for line in seconds.splitlines()]
    whole = all(rows) and [int(row[1]) for row in rows] == list(range(len(rows)))
    return sum(int(row[2]) for row in rows) if whole else None


def untimed(spans, seconds):
    """What is missing to say how fast pgbench was. That is no word on what it lost."""
    return [*([] if summary(spans) else ["the summary of its times"]), *([] if seconds else ["the count for each second"])]


def check(out, sums, spans, seconds):
    """`out` is what pgbench ended with, `sums` what the database made of it,
    `seconds` how many transactions its log has in each second."""
    found, done, told = Found(), finished(out), SUMS.fullmatch(sums.strip())
    if done is None or number(r"^exit (\d+)$", out) is None:
        found.unshown.append("how pgbench ended")
        return found
    if number(r"^exit (\d+)$", out) != 0 or number(r"^number of failed transactions: (\d+)", out) != 0:
        found.wrong.append("a connection or a transaction of pgbench failed")
    if not told:
        found.unshown.append("what the database holds of pgbench's transactions")
        return found
    wrong = [f"{name} {told[name]}" for name in ZERO if told[name] != "0"]
    if int(told["history"]) != done:
        wrong.append(f"history {told['history']} of {done}")
    if seconds and counted(seconds) != done:
        found.unshown.append("a count for each second that adds up to what pgbench finished")
    if wrong:
        found.wrong.append(f"the database does not hold what pgbench was told: {', '.join(wrong)}")
    found.lines += [f"pgbench: {done} transactions finished, {told['history']} in the database, {told['balances']} balances that do not add up", *spans.splitlines(),
                    *(f"TIMES NOT SHOWN: {what}" for what in untimed(spans, seconds))]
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
