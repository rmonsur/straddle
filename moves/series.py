"""The announced benchmark, put together from three things that were made apart:
the plan that the draw gave, the ledger, and the files of the runs. What one of
them has and another does not is either told as a row or stops the page.
"""
import hashlib
import json
import sys
from pathlib import Path

import evidence
import report
import transactions
import workload
from journal import events, named, seconds_between

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench"))
import ledger
import outcome
import plan
import plan_second

ANNOUNCED = evidence.ROOT / "2026-12-31-announced"
SECOND = evidence.ROOT / "2027-01-01-second"
STILL = (plan.NO_MOVE, plan_second.APART)
MICRO_IN_MILLI = 1000
NOT_RUN, NOT_BEGUN, LOST = "NOT_RUN", "NOT_BEGUN", "INCOMPLETE"
SETUP = "INVALID_SETUP"
MAY_LACK_FILES = (LOST, SETUP)
WORDS = {*outcome.DONE.values(), "ABORTED_FOR_ANOTHER_REASON", "LOSS_OR_CORRUPTION", LOST, SETUP, NOT_RUN}
# bench/client.sh waits this long after each order, so so many of them took at least that.
ORDER_EVERY = 0.1


def pairs_of(lines):
    """START and END of each slot, and what is wrong with how they follow each other."""
    begun, wrong, open_slot = {}, [], None
    for line in lines:
        slot = line.get("slot")
        if line["event"] == ledger.OPENS:
            if open_slot:
                wrong.append(f"{slot} began before {open_slot} ended")
            begun, open_slot = {**begun, slot: (line, None)}, slot
        elif line["event"] == ledger.CLOSES:
            if slot != open_slot:
                wrong.append(f"{slot} ended and was not the one that ran")
            begun, open_slot = {**begun, slot: (begun.get(slot, ({}, None))[0], line)}, None
            if line.get("outcome") not in WORDS:
                wrong.append(f"{slot} ended with a word that the rules do not have")
    return begun, wrong


def planned(plan_text):
    """What a START says of its slot, as the plan does."""
    return tuple(plan_text.splitlines()[0].split("\t")[1:])


def not_as_planned(slots, begun, names):
    """A slot is begun as it was planned. One for which the time was over may
    say only its name: bench/run wrote no more than that at first."""
    for slot in slots:
        start, end = begun.get(slot["slot"], (None, None))
        if start and not (end and end.get("outcome") == NOT_RUN and not set(names) & set(start)):
            yield from (f"{slot['slot']} began with another {name} than planned" for name in names if start.get(name) != slot[name])


def broken(plan_text, ledger_text, files):
    """What does not fit together. `files` are the slots that there are runs of."""
    lines, slots = [json.loads(line) for line in ledger_text.splitlines()], plan.read(plan_text)
    names = [slot["slot"] for slot in slots]
    begun, wrong = pairs_of(lines)
    extras = [name for name in begun if name not in names]
    told = [line.get("plan_sha256") for line in lines if line["event"] == "PLAN"]
    if told != [hashlib.sha256(plan_text.encode()).hexdigest()]:
        wrong.append("the ledger names another plan")
    if len(set(names)) != len(names):
        wrong.append("the plan has a slot twice")
    if [name for name in begun if name in names] != [name for name in names if name in begun]:
        wrong.append("the slots were not begun in the order of the plan")
    for name in extras:
        if not any(line["event"] == "NOTE" and line.get("about") == name and line["n"] < begun[name][0].get("n", 0) for line in lines):
            wrong.append(f"{name} is not in the plan, and the ledger did not say so before it began")
        wrong += [f"{name} began without its {field}" for field in planned(plan_text) if field not in begun[name][0]]
    for name, (_, end) in begun.items():
        if name not in files and (end or {}).get("outcome") not in (*MAY_LACK_FILES, NOT_RUN):
            wrong.append(f"there are no files of {name}")
    wrong += [f"there are files of {name}, which the ledger does not have" for name in sorted(set(files)) if name not in begun]
    wrong += [f"there are files of {name} twice" for name in sorted(set(files)) if list(files).count(name) > 1]
    return [*ledger.broken(ledger_text), *wrong, *not_as_planned(slots, begun, planned(plan_text))]


def joined(plan_text, ledger_text):
    """One row for each slot of the plan, begun or not, and after them the runs outside it."""
    slots = plan.read(plan_text)
    begun, _ = pairs_of(json.loads(line) for line in ledger_text.splitlines())
    names = {slot["slot"] for slot in slots}
    rows = [(slot, False) for slot in slots] + [(start, True) for name, (start, _) in begun.items() if name not in names]
    return [{**{name: slot[name] for name in ("slot", *planned(plan_text))}, "extra": extra, **(end_of(begun, slot["slot"]))} for slot, extra in rows]


def end_of(begun, name):
    """How it ended, and the line of the ledger that says so."""
    end = begun[name][1] if name in begun else {"outcome": NOT_BEGUN, "n": None}
    return {"outcome": end["outcome"], "why": end.get("why", "").replace("_", " "), "line": None if end["n"] is None else end["n"] + 1}


def load_before(record, before):
    """For how long the load had run at least, by what its programs said before
    the move was asked for."""
    if "load_s" in (record.get("timing") or {}):
        return record["timing"]["load_s"]
    if record["program"] == "pgbench":
        return round(len(workload.orders_of(before)) * ORDER_EVERY, 1)
    at = [float(match["at"]) for match in workload.said(before)]
    return round(max(at) - min(at), 1)


def of_run(row, log):
    """What the files of a run add to its row."""
    record = report.record_of(log)
    source, target = (events(report.text(log, side), record["machine"]) for side in evidence.JOURNALS)
    ran = [event for event in named("run", target) if event.fields.get("restored") == "true"]
    switched, came = named("switch", source), named("complete", target)
    if record["program"] == "pgbench":
        spans = report.text(log, "spans")
        timed = not transactions.untimed(spans, report.text(log, "seconds"))
        said = spans.splitlines()[1].strip().replace("since", "from the scheduled", 1) if timed else ""
        stall = round(transactions.summary(spans)["since"]["longest"]) if timed else None
    elif record["program"] == "stress":
        said, stall = next((line.strip() for line in report.report(log)[0] if line.strip().startswith("stress-ng")), ""), None
    else:
        said = next(line.strip() for line in report.report(log)[0] if line.strip().startswith("longest without"))
        stall = transactions.number(r"(\d+) ms", said)
    return {**row, "name": log.name, "vx": record.get("vx_seconds"), "said": said or "its times are not shown", "stall_ms": stall,
            **({"load_s": load_before(record, report.text(log, "before"))} if row["arm"] not in STILL else {}),
            **({"hold_ms": switched[0].number("held_us") / MICRO_IN_MILLI} if switched else {}),
            **({"tail": round(seconds_between(ran[0].utc, came[-1].utc), 3)} if ran and came else {})}


def rows(directory=ANNOUNCED):
    """All of the benchmark, as the site and the replay show it."""
    logs = [directory / line.split("\t")[0] for line in (directory / evidence.INDEX).read_text().splitlines()]
    slots = [log.name.split("-")[1] for log in logs]
    told = [(directory / name).read_text() for name in ("plan.tsv", "ledger.jsonl")]
    wrong = broken(*told, slots)
    if wrong:
        raise ValueError("; ".join(wrong))
    files = dict(zip(slots, logs))
    return [of_run(row, files[row["slot"]]) if row["slot"] in files else {**row, "name": row["slot"], "vx": None, "said": row["why"]} for row in joined(*told)]
