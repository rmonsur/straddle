"""Makes site/lib/data.json, all numbers and lines of the site's charts, from the evidence.

    for_site.py          writes it
    for_site.py check    whether it is what the evidence makes of it
"""
import json
import sys

import evidence
import page
import rates
import report
import second
import series
import transactions
import workload

DATA = evidence.ROOT.parent / "site" / "lib" / "data.json"
WRITERS, BEFORE, STEP = 4, 20, 2
MEAN_OF = 5


def speed(log):
    """[seconds since the move began, MB/s over the ten seconds from then], every other second."""
    before, after = (workload.said(report.text(log, kind)) for kind in ("before", "after"))
    began = max(float(match["at"]) for match in before)
    spells = rates.spells_of(after, WRITERS)
    first, last = max(own[0][0] for own in spells), min(own[-1][1] for own in spells)
    starts = range(-BEFORE, int(last - began) - rates.WINDOW, STEP)
    return [[start, round(rates.rate_in(spells, began + start))] for start in starts if began + start >= first]


def transactions_of(run):
    """[seconds from the plan's second, pgbench's transactions a second in the
    five seconds from then]. No five seconds lie on both sides of that second.
    It is counted from the first transaction, and is not when the move was
    asked for: that came later, and when exactly was not kept."""
    log, mark = series.ANNOUNCED / run["name"], int(run["after_s"])
    each = [int(line.split()[1]) for line in report.text(log, "seconds").splitlines()]
    # The last second is not a whole one.
    firsts = range(mark % MEAN_OF, len(each) - MEAN_OF, MEAN_OF)
    return [[first - mark, round(sum(each[first:first + MEAN_OF]) / MEAN_OF)] for first in firsts]


def pgbench_of(run):
    """Nothing where its times are not whole: then none are shown."""
    spans, seconds = (report.text(series.ANNOUNCED / run["name"], kind) for kind in ("spans", "seconds"))
    if transactions.untimed(spans, seconds):
        return []
    return [{"name": run["name"], "arm": run["arm"], "points": transactions_of(run), "summary": transactions.summary(spans)}]


def numbers():
    told = page.numbers()
    compared = [run for run in told["runs"] if run["group"] == "compared"]
    lines = [{"name": run["name"], "role": run["role"], "set": run["series_set"], "points": speed(page.SHOWN / "compared" / run["name"])} for run in compared]
    pgbench = [line for run in told["bench"] if run["workload"] == "pgbench" and run["name"] != run["slot"] for line in pgbench_of(run)]
    return {**told, "speed": lines, "pgbench": pgbench, "second": second.read(series.SECOND)}


def text():
    return json.dumps(numbers(), indent=1) + "\n"


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        sys.exit(0 if DATA.read_text() == text() else f"{DATA.name} is not what the evidence makes of it: run moves/for_site.py")
    DATA.write_text(text())
