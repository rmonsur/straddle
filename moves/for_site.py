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
    """[seconds since the moment of the move, pgbench's transactions a second in the five seconds from then]."""
    each = [int(line.split()[1]) for line in report.text(page.ANNOUNCED / run["name"], "seconds").splitlines()]
    # The last second is not a whole one.
    spells = [each[first:first + MEAN_OF] for first in range(0, len(each) - MEAN_OF, MEAN_OF)]
    return [[first * MEAN_OF - int(run["after_s"]), round(sum(spell) / MEAN_OF)] for first, spell in enumerate(spells)]


def numbers():
    told = page.numbers()
    compared = [run for run in told["runs"] if run["group"] == "compared"]
    lines = [{"name": run["name"], "role": run["role"], "set": run["series_set"], "points": speed(page.SHOWN / "compared" / run["name"])} for run in compared]
    pgbench = [{"name": run["name"], "arm": run["arm"], "points": transactions_of(run)} for run in told["bench"] if run["workload"] == "pgbench" and run["slot"] != run["name"]]
    return {**told, "speed": lines, "pgbench": pgbench}


def text():
    return json.dumps(numbers(), indent=1) + "\n"


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        sys.exit(0 if DATA.read_text() == text() else f"{DATA.name} is not what the evidence makes of it: run moves/for_site.py")
    DATA.write_text(text())
