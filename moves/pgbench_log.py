"""pgbench's own log of each announced run, for anyone to add up again.

    pgbench_log.py pack LOG...   packs LOG.trips, and names every file that was read of the runs
    pgbench_log.py check         whether the packed logs give the numbers that were published

A line of the log is a transaction: its connection, its number there, how long
it took, and when it ended. `check` wants every connection's numbers without a
gap, as many in all as the database held, and the same counts for each second
and the same summary as the run has in the evidence.

The summary counts from when the client began, which was read during the run and
not kept. `pack` fits it: START.tsv has, for each run, a time before the first
transaction with which every number of the summary comes out as it did. Others
close to it do the same, so it is not the start itself.
"""
import hashlib
import json
import lzma
import re
import sys
from bisect import bisect_left
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import evidence
import report
import series
import transactions

PACKED = series.ANNOUNCED / "pgbench-log"
STARTS, FILES = "START.tsv", "FILES.tsv"
LONG = 480
# In milliseconds: how far back a start is looked for, how finely, and more finely yet.
REACH, COARSE, FINE = 2500, 5, 0.1


def origin(log):
    """When the first transaction began."""
    return min(ended - took for _, ended, took in transactions.trips(log))


def found_again(log, spans):
    """The milliseconds from the client's start to the first transaction that give `spans`."""
    said, first = transactions.summary(spans), origin(log)
    after, ends = said["before"]["second"], sorted(ended for _, ended, _ in transactions.trips(log))
    near = [ms for ms in range(0, REACH, COARSE) if round(bisect_left(ends, after + first - ms / 1000) / after) == said["before"]["rate"]]

    def slowest(ms):
        began = first - ms / 1000
        each = Counter(int(ended - began) for ended in ends if ended - began <= LONG)
        # The second in which the plan's falls is a whole one: `after` is an integer.
        return [min(each[second] for second in part) for part in (range(int(after)), range(int(after), LONG))]

    wanted = [said[when]["slowest"] for when in ("before", "since")]
    steps = range(round((min(near) - COARSE) / FINE), round((max(near) + COARSE) / FINE) + 1)
    for step in steps:
        ms = round(step * FINE, 1)
        if slowest(ms) == wanted and transactions.spans(log, first - ms / 1000, after, LONG) == spans:
            return ms
    raise ValueError("no start gives this summary")


def unlike(log, ms, spans, seconds, out):
    """What of a log does not come to what was published of its run."""
    wrong, numbers = [], {}
    for line in log.splitlines():
        who, number = map(int, line.split()[:2])
        if number != numbers.get(who, 0) + 1:
            wrong.append(f"connection {who} has no transaction before its {number}")
        numbers[who] = number
    if sum(numbers.values()) != transactions.finished(out):
        wrong.append("another number of transactions")
    if transactions.each_second(log) != seconds:
        wrong.append("other counts for each second")
    if transactions.spans(log, origin(log) - ms / 1000, transactions.summary(spans)["before"]["second"], LONG) != spans:
        wrong.append("another summary")
    return wrong


def told(log):
    """In a line what its transactions come to, over the whole run."""
    first, trips = origin(log), list(transactions.trips(log))
    _, ended, took = max(trips, key=lambda trip: trip[2])
    each = Counter(who for who, _, _ in trips)
    return (f"{len(trips)} transactions of {len(each)} connections, {min(each.values())} to {max(each.values())} each; "
            f"the longest of all took {took * 1000:.0f} ms and ended {ended - first:.1f} s after the first began")


def pack_one(log):
    trips = Path(f"{log}.trips").read_text()
    (PACKED / f"{Path(log).name}.trips.xz").write_bytes(lzma.compress(trips.encode()))
    return f"{Path(log).name}\t{found_again(trips, report.text(log, 'spans'))}\n"


def files_of(logs):
    """Every file that was read of each run, by its digest, once all of them
    together have the digest that the ledger has."""
    ends = {line["slot"]: line for line in map(json.loads, (series.ANNOUNCED / "ledger.jsonl").read_text().splitlines()) if line["event"] == "END"}
    for log in map(Path, logs):
        files = sorted(log.parent.glob(f"{log.name}.*"))
        slot, whole = log.name.split("-")[1], hashlib.sha256(b"".join(file.name.encode() + file.read_bytes() for file in files)).hexdigest()
        if whole != ends[slot]["files_sha256"]:
            sys.exit(f"{log} is not what the ledger has")
        yield from (f"{file.name}\t{file.stat().st_size}\t{hashlib.sha256(file.read_bytes()).hexdigest()}\n" for file in files)


def pack(logs):
    PACKED.mkdir(exist_ok=True)
    (PACKED / FILES).write_text("".join(files_of(logs)))
    with ProcessPoolExecutor() as pool:
        starts = list(pool.map(pack_one, [log for log in logs if Path(f"{log}.trips").exists()]))
    (PACKED / STARTS).write_text("".join(starts))
    evidence.texts(PACKED, [file.name for file in PACKED.iterdir() if file.name != evidence.TEXTS])


def check_one(row):
    name, ms = row
    raw = lzma.decompress((PACKED / f"{name}.trips.xz").read_bytes())
    named = re.search(rf"^{re.escape(name)}\.trips\t\d+\t(\w+)$", (PACKED / FILES).read_text(), re.M)
    log, run = raw.decode(), series.ANNOUNCED / name
    wrong = [] if named and named[1] == hashlib.sha256(raw).hexdigest() else ["another digest than in " + FILES]
    return name, told(log), wrong + unlike(log, float(ms), *(report.text(run, kind) for kind in ("spans", "seconds", "out")))


def check():
    starts = [line.split("\t") for line in (PACKED / STARTS).read_text().splitlines()]
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(check_one, starts))
    for name, said, wrong in results:
        print(f"{name}\n  {said}\n  {'NOT AS PUBLISHED: ' + '; '.join(wrong) if wrong else 'the published counts and summary come out of it'}")
    runs = {row["name"] for row in series.rows() if row["workload"] == "pgbench"}
    missing = runs - {name for name, _, _ in results}
    print("".join(f"{name} has no log\n" for name in sorted(missing)), end="")
    return 1 if missing or any(wrong for _, _, wrong in results) else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["pack"] and len(sys.argv) > 2:
        pack(sys.argv[2:])
    elif sys.argv[1:] == ["check"]:
        sys.exit(check())
    else:
        sys.exit(__doc__)
