"""The tables of the second announced benchmark, as docs/benchmark-2.md said
before the draw that they would be: python3 moves/second.py"""
import sys
from pathlib import Path
from statistics import median

import report
import series
import transactions

ARMS, CONTROLS = ("stock", "off", "on"), ("none", "apart")
MOVED = ("COMPLETE_LATE", "COMPLETE_ORDINARY")
NOTHING = "-"


def with_speed(directory, row):
    """The row, and for pgbench its speed since the second of the move."""
    since = transactions.summary(report.text(directory / row["name"], "spans")).get("since") if row["workload"] == "pgbench" else None
    return {**row, "rate_since": since["rate"], "p99": since["p99"]} if since else row


def comparable(directory, row):
    record = report.record_of(directory / row["name"])
    return bool(record) and not report.not_comparable(record)


def read(directory):
    rows = [with_speed(directory, row) for row in series.rows(directory)]
    return [{**row, "comparable": comparable(directory, row)} for row in rows]


def of(rows, workload, arm):
    return [row for row in rows if (row["workload"], row["arm"]) == (workload, arm) and row["block"] != "sweep"]


def spread(values, digits=0):
    """Each value in the order of the blocks, their median, and nothing where there is none."""
    there = [value for value in values if value is not None]
    if not there:
        return NOTHING
    each = " / ".join(NOTHING if value is None else f"{value:.{digits}f}" for value in values)
    return f"{median(there):.{digits}f} ({each})"


def timed(rows, name, digits=0):
    return spread([row.get(name) if row["comparable"] else None for row in rows], digits)


def shares(rows, workload, arm, name):
    """A build's number as a share of that of the run without a move in its block."""
    still = {row["block"]: row.get(name) for row in of(rows, workload, "none") if row["comparable"]}
    return spread([100 * row[name] / still[row["block"]] if row["comparable"] and row.get(name) and still.get(row["block"]) else None
                   for row in of(rows, workload, arm)])


def table(head, body):
    return "\n".join(["| " + " | ".join(line) + " |" for line in (head, ["---"] * len(head), *body)]) + "\n"


def ended(rows):
    body = []
    for workload in ("writers", "stress", "pgbench"):
        for arm in ARMS:
            mine = of(rows, workload, arm)
            moves = [row if row["outcome"] in MOVED else {**row, "comparable": False} for row in mine]
            body.append([workload, arm, f"{sum(row['outcome'] in MOVED for row in mine)} of {len(mine)}", ", ".join(row["outcome"] for row in mine),
                         timed(moves, "vx", 1), timed(moves, "hold_ms"), timed(moves, "tail", 1)])
    return table(["Workload", "Build", "Moved", "Ends", "vx answered, s", "Stood still, ms", "Last page after, s"], body)


def felt(rows):
    body = [[arm, timed(of(rows, "writers", arm), "stall_ms")] for arm in (*ARMS, "none")]
    speeds = [[arm, *(timed(of(rows, "pgbench", arm), name, digits) for name, digits in (("rate_since", 0), ("p99", 1))),
               *(shares(rows, "pgbench", arm, name) for name in ("rate_since", "p99")), timed(of(rows, "pgbench", arm), "stall_ms")] for arm in (*ARMS, *CONTROLS)]
    return (table(["writers", "Longest without a write, ms"], body) + "\n"
            + table(["pgbench", "Transactions a second", "99 % within, ms", "Speed, % of none", "99 %, % of none", "Longest, ms"], speeds))


def sweep(rows):
    swept = sorted((row for row in rows if row["block"] == "sweep"), key=lambda row: (int(row["load"]), row["arm"]))
    return table(["MB/s", "Build", "End", "vx answered, s", "Longest without a write, ms"],
                 [[row["load"], row["arm"], row["outcome"], *(NOTHING if row.get(name) is None else f"{row[name]}" for name in ("vx", "stall_ms"))] for row in swept])


def main():
    rows = read(Path(sys.argv[1]) if len(sys.argv) > 1 else series.SECOND)
    left_out = [f"{row['slot']} ({row['workload']}, {row['arm']}, {row['block']})" for row in rows if not row["comparable"]]
    print("Median, and each block's in brackets.\n")
    print("\n".join((ended(rows), felt(rows), sweep(rows))))
    print(f"Times left out: {', '.join(left_out) or 'none'}")


if __name__ == "__main__":
    main()
