"""Post-hoc comparison of all six full-load on/off pairs from 1 January.

Run python3 moves/efficiency.py from the checkout. No servers or dependencies.
The counters cover both directions over the entire observation, including the
post-copy tail. A release and a policy abort are different terminal events.
"""
import re
import sys
from dataclasses import dataclass

import evidence
import report
import second
import series
import verdict
from journal import moment, named

GIB = 1 << 30
WORK = ("writers", "stress")
BUILDS = ("worker", "vmm", "host_module")


@dataclass(frozen=True)
class Observation:
    slot: str
    sent: int
    end_s: float
    rounds_s: tuple
    operations: int
    binaries: tuple


def counted(record):
    """Sum each worker's outbound peer class once. No RX or payload added."""
    total = 0
    for side in ("one", "two"):
        link = record["link"][side]
        start, end = link["before"], link["after"]
        if (record["shaped"][side] is not True or link["stayed"] is not True
                or type(start) is not int or type(end) is not int or not 0 <= start <= end):
            raise ValueError(f"unusable class counter on {side}")
        total += end - start
    return total


def observe(row):
    log = series.SECOND / row["name"]
    record = report.record_of(log)
    on = row["arm"] == "on"
    expected = "COMPLETE_LATE" if on else "POLICY_ABORT"
    # vx-at is run on worker one. Only subtract journal timestamps on that host.
    if (record["from"] != "one" or record["to"] != "two" or record["rate"] != "1gbit"
            or record["set"] != row["slot"] or record["program"] != row["workload"]
            or row["outcome"] != expected or not row["comparable"]):
        raise ValueError(f"unexpected run or timing in {log.name}")
    source, _, _, result = report.inspect_run(log, record)
    if result.status != (verdict.PASS if on else verdict.EXPECTED_ABORT):
        raise ValueError(f"unexpected verdict in {log.name}")
    builds = [record["builds"][s] for s in ("one", "two")]
    binaries = tuple(builds[0][key] for key in BUILDS)
    if any(b["move_late"] != str(int(on)) or tuple(b[k] for k in BUILDS) != binaries for b in builds):
        raise ValueError(f"unmatched worker builds in {log.name}")
    timing = record["timing"]
    if timing["target_s"] != int(row["after_s"]) or round(timing["asked"] - timing["go"][1], 3) != timing["load_s"]:
        raise ValueError(f"unmatched request time in {log.name}")
    terminal, = named("release" if on else "abort", source)
    stop = moment(terminal.utc).timestamp()
    if not timing["asked"] < stop <= moment(record["ended"]["one"]).timestamp():
        raise ValueError(f"terminal event outside the observation in {log.name}")
    rounds = tuple(moment(e.utc).timestamp() - timing["asked"] for e in named("round", source))
    operations = 0
    if row["workload"] == "stress":
        # Four stress-ng workers report one aggregate count for the whole run.
        metric, = re.findall(r"\] vm +(\d+) +([\d.]+)", report.text(log, "after"))
        if float(metric[1]) < 360:
            raise ValueError(f"short stress-ng run in {log.name}")
        operations = int(metric[0])
    return Observation(row["slot"], counted(record), stop - timing["asked"], rounds, operations, binaries)


def pairs():
    if evidence.broken_seal():
        raise ValueError("the evidence does not match EVIDENCE.sha256")
    rows = second.read(series.SECOND)
    result = {}
    for task in WORK:
        for block in ("1", "2", "3"):
            selection = [r for r in rows if r["workload"] == task and r["block"] == block
                         and r["arm"] in ("off", "on")]
            if (sorted(r["arm"] for r in selection) != ["off", "on"]
                    or len({(r["seed"], r["after_s"]) for r in selection}) != 1
                    or any(r["load"] != "full" or r["extra"] for r in selection)):
                raise ValueError(f"incomplete or unmatched pair for {task} block {block}")
            pair = {r["arm"]: observe(r) for r in selection}
            if pair["off"].binaries != pair["on"].binaries:
                raise ValueError("the two arms were built differently")
            result[task, block] = pair
    return result


def total(data, arm, field):
    return sum(getattr(pair[arm], field) for pair in data.values())


def show(data):
    print("1 Jan 2027  |  Post-hoc replay  |  1 Gbit/s  |  Same fork, late pages off vs on")
    released = sum(pair["on"].end_s <= 115 for pair in data.values())
    progress = {(sum(t <= 115 for t in run.rounds_s), len(run.rounds_s))
                for run in (pair["off"] for pair in data.values())}
    stages = ", ".join(f"{logged}/{total}" for logged, total in sorted(progress))
    print(f"At 115 s: on released source memory in {released}/{len(data)} runs."
          f" Off had logged {stages} copy rounds.\n")
    print("                    Off / on slots           Both directions, GiB    Source clock, s")
    print("                                             off       on      less    abort   release")
    for (task, block), pair in data.items():
        off, on = pair["off"], pair["on"]
        label = "stress-ng" if task == "stress" else task
        print(f"{label:<10} {block}   {off.slot} / {on.slot}  {off.sent / GIB:7.3f}  {on.sent / GIB:7.3f}"
              f"   {1 - on.sent / off.sent:5.1%}   {off.end_s:6.2f}   {on.end_s:6.2f}")
    off, on = (total(data, arm, "sent") for arm in ("off", "on"))
    print(f"\nSix aborts: {off / GIB:.2f} GiB. Six completions: {on / GIB:.2f} GiB."
          f"  {1 - on / off:.1%} less traffic, including late pages.")
    print("All peer traffic over each recorded interval. Times start at the move request.")
    print("The six off/on comparisons omit stock, ordinary pgbench and the write-rate sweep.")
    print("Release ends the source memory dependency. An abort leaves the VM on the source.")
    off, on = (total(data, arm, "operations") for arm in ("off", "on"))
    print(f"stress-ng only, three 360 s runs per arm: {off:,} vs {on:,} bogo ops ({on / off - 1:+.1%}).")


if __name__ == "__main__":
    try:
        show(pairs())
    except (ValueError, OSError, KeyError) as error:
        sys.exit(f"Comparison stopped: {error}")
