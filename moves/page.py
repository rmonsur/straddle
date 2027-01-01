"""Makes docs/replay.html, one page that needs no network, from the evidence.

    page.py          writes it
    page.py check    whether it is what the evidence makes of it

moves/replay.html is the page without its numbers. It came with the review of
31 December, whose own reading of the same runs agreed with this one.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import evidence
import report
import series
import verdict
from journal import named, seconds_between

HERE = Path(__file__).resolve().parent
TEMPLATE, PAGE, NUMBERS = HERE / "replay.html", HERE.parent / "docs" / "replay.html", "/* the numbers */"
SHOWN = evidence.ROOT / "2026-12-30-second"
GROUPS = ("compared", "drain", "faster", "faults", "postgres")
MICRO_IN_MILLI = 1000


def role(record):
    build = record["builds"]["one"]
    return "stock" if build["built_from"].startswith("virtax@") else "on" if build["move_late"] == "1" else "off"


def of_drain(record, source):
    drain, reboot = record["drain"], record.get("reboot")
    since = {"after_drain": named("release", source)[-1].utc}
    if reboot:
        since.update(asked=reboot["asked"], wait=reboot["waited"][0], down=reboot["went_down"], up=reboot["came_up"])
    return {"drain": drain["seconds"], **{name: round(seconds_between(drain["drained"], when), 3) for name, when in since.items()},
            **({"boot": [reboot["boot_before"][:8], reboot["boot_after"][:8]]} if reboot else {})}


def run(group, log):
    """What the page says of one run."""
    record = report.record_of(log)
    source, target, found, result = report.inspect_run(log, record)
    said = {"group": group, "name": log.name, "role": role(record), "verdict": result.status, "vm": record["machine"], "mode": record["expected"],
            "series_set": record["set"], "vx": record.get("vx_seconds")}
    for event in named("switch", source):
        said["hold_ms"] = event.number("held_us") / MICRO_IN_MILLI
    if record["expected"] == verdict.LATE:
        ran = next(event for event in named("run", target) if event.fields.get("restored") == "true")
        said["tail"] = round(seconds_between(ran.utc, named("complete", target)[-1].utc), 3)
    if record.get("fault"):
        said.update(fault=record["fault"]["kind"], observed=record["fault"].get("dropped") or record["fault"].get("process"))
    said.update(of_drain(record, source) if "drain" in record else {})
    return {**said, **found.measurements}


def logs(directory):
    return [directory / line.split("\t")[0] for line in (directory / evidence.INDEX).read_text().splitlines()]


def numbers():
    split = {file.name: float(re.search(r"([\d.]+) times as fast", file.read_text(errors="replace"))[1])
             for file in sorted((SHOWN / "split").glob("split-*"))}
    counts = Counter(line.split("\t")[1] for index in evidence.ROOT.rglob(evidence.INDEX) for line in index.read_text().splitlines())
    return {"counts": dict(sorted(counts.items())), "split": split, "runs": [run(group, log) for group in GROUPS for log in logs(SHOWN / group)], "bench": series.rows()}


def page():
    return TEMPLATE.read_text().replace(NUMBERS, json.dumps(numbers(), separators=(",", ":")))


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        sys.exit(0 if PAGE.read_text() == page() else f"{PAGE.name} is not what the evidence makes of it: run moves/page.py")
    PAGE.write_text(page())
