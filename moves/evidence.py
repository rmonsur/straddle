"""Puts runs into evidence/, for anyone to read again without a server.

    evidence.py pack DIRECTORY LOG...    keeps of each run what its verdict reads
    evidence.py check [DIRECTORY]        reads all runs again: python3 moves/evidence.py check

A run is packed whatever its verdict. Only lines the verdict reads are kept, so
nothing else that a server logged gets out. `check` fails when a verdict is
another one than INDEX.tsv says, or a file is not as it was packed.
"""
import gzip
import hashlib
import sys
from pathlib import Path

import report
import workload
from journal import events

ROOT = Path(__file__).resolve().parent.parent / "evidence"
INDEX = "INDEX.tsv"
JOURNALS, SAMPLES = ("source", "target"), ("before", "settled", "after")


def kept_of(log, kind, record):
    """What of one file is needed, and nothing else."""
    text = report.text(log, kind)
    if kind in JOURNALS:
        return "".join(event.text + "\n" for event in events(text, record["machine"]))
    if kind in SAMPLES and record.get("program") != "orders":
        return "".join(line.strip() + "\n" for line in text.splitlines() if workload.SAID.match(line.strip()) or "BAD" in line)
    return text


def zipped(text):
    return gzip.compress(text.encode(), mtime=0)


def digest(run):
    """Of all files of a run, by name."""
    whole = hashlib.sha256()
    for file in sorted(run.parent.glob(f"{run.name}.*")):
        whole.update(file.name.encode() + b"\0" + gzip.decompress(file.read_bytes()) + b"\0")
    return whole.hexdigest()[:16]


def pack(directory, logs):
    into = Path(directory)
    into.mkdir(parents=True, exist_ok=True)
    rows = dict(line.split("\t", 1) for line in (into / INDEX).read_text().splitlines()) if (into / INDEX).exists() else {}
    for log in map(Path, logs):
        record, was = report.record_of(log), report.report(log)[1]
        if record is None:
            sys.exit(f"{log} has no record")
        run = into / log.name
        for kind in ("json", "vx", *JOURNALS, *SAMPLES, "kept"):
            Path(f"{run}.{kind}.gz").write_bytes(zipped(kept_of(log, kind, record)))
        if report.report(run)[1] != was:
            sys.exit(f"{log} reads otherwise once packed")
        rows[log.name] = f"{was.status}\t{digest(run)}"
        print(f"{log.name}: {was.status}")
    (into / INDEX).write_text("".join(f"{name}\t{row}\n" for name, row in sorted(rows.items())))


def check(directory):
    wrong = runs = 0
    for index in sorted(Path(directory).rglob(INDEX)):
        for line in index.read_text().splitlines():
            name, status, wanted = line.split("\t")
            lines, result = report.report(index.parent / name)
            print(f"\n{index.parent.name}/{name}")
            report.show(lines, result)
            runs += 1
            if result.status != status or digest(index.parent / name) != wanted:
                wrong += 1
                print("NOT AS IT WAS PACKED")
    print(f"\n{runs} runs read again, {wrong} not as they were packed")
    return 1 if wrong or not runs else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["pack"] and len(sys.argv) > 3:
        pack(sys.argv[2], sys.argv[3:])
    elif sys.argv[1:2] == ["check"]:
        sys.exit(check(sys.argv[2] if len(sys.argv) > 2 else ROOT))
    else:
        sys.exit(__doc__)
