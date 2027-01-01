"""Puts runs into evidence/, for anyone to read again without a server.

    evidence.py pack DIRECTORY LOG...    keeps of each run what its verdict reads
    evidence.py texts DIRECTORY NAME...  indexes texts that are there already
    evidence.py seal                     writes EVIDENCE.sha256, which names every file
    evidence.py check [DIRECTORY]        reads all runs again: python3 moves/evidence.py check

A run is packed whatever its verdict. Only lines the verdict reads are kept, so
nothing else that a server logged gets out. `check` fails when a verdict is
another one than INDEX.tsv says, or a file is not as it was packed, or is in no
index. What is no move, such as what a machine on two servers printed, has a
TEXTS.tsv, and `check` looks in it for what it is there to show.

EVIDENCE.sha256 lies outside evidence/, so that a run and its line cannot be
taken out together unseen. `shasum -c EVIDENCE.sha256` reads it without us.
"""
import gzip
import hashlib
import sys
from pathlib import Path

import owed
import report
import transactions
import workload
from journal import events

ROOT = Path(__file__).resolve().parent.parent / "evidence"
INDEX, TEXTS = "INDEX.tsv", "TEXTS.tsv"
SEAL = ROOT.parent / "EVIDENCE.sha256"
# For readers, and in no index. Python leaves the other when it runs what is there.
NOT_INDEXED, LEFT_BY_PYTHON = "README.md", "__pycache__"
# The runs of 28 December come with a program and digests of their own.
OWN_CHECK = "checksums.json"
# What a machine on two servers must have printed: its program's exact totals.
SPLIT_DID, LIFE_CHECKS = "664579 primes, 40000 adds, 4000 locked adds", 20
JOURNALS, SAMPLES = ("source", "target"), ("before", "settled", "after")
ONLY_SOME = ("looks", "hook", "out", "sums", "spans", "seconds")


def reading(log):
    """What there is to say of a run, and its verdict. One with looks is a drain
    of a cluster that keeps what is owed, which is judged by what that said."""
    return owed.reading(log) if report.text(log, "looks") else report.report(log)


def kept_of(log, kind, record):
    """What of one file is needed, and nothing else."""
    text = report.text(log, kind)
    if kind == "seconds":
        # pgbench's own log has a line for each transaction, half a million of them.
        return text or transactions.each_second(report.text(log, "trips"))
    if kind in JOURNALS:
        return "".join(event.text + "\n" for event in events(text, record["machine"]))
    if kind == "hook":
        # The second word is the server's own name in its cloud.
        return "".join(f"{when} {record['from']} {said}\n" for when, _, said in (line.split(" ", 2) for line in text.splitlines() if line.strip()))
    if kind in SAMPLES and record.get("program") not in ("orders", "pgbench", "stress"):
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
        record, was = report.record_of(log), reading(log)[1]
        if record is None:
            sys.exit(f"{log} has no record")
        run = into / log.name
        for kind in ("json", "vx", *JOURNALS, *SAMPLES, "kept", *ONLY_SOME):
            if kind in ONLY_SOME and not kept_of(log, kind, record):
                continue
            Path(f"{run}.{kind}.gz").write_bytes(zipped(kept_of(log, kind, record)))
        if reading(run)[1] != was:
            sys.exit(f"{log} reads otherwise once packed")
        rows[log.name] = f"{was.status}\t{digest(run)}"
        print(f"{log.name}: {was.status}")
    (into / INDEX).write_text("".join(f"{name}\t{row}\n" for name, row in sorted(rows.items())))


def texts(directory, files):
    """Indexes texts that are in the directory already."""
    into = Path(directory)
    rows = [f"{name}\t{hashlib.sha256((into / name).read_bytes()).hexdigest()}\n" for name in sorted(files)]
    (into / TEXTS).write_text("".join(rows))


def shows(name, text):
    """Whether a text shows what it is there for."""
    if name.startswith("split-"):
        return SPLIT_DID in text and "times as fast" in text
    if name.startswith("tests-"):
        ends = [line for line in text.splitlines() if line.startswith("test result: ")]
        return bool(ends) and all(line.startswith("test result: ok. ") and " 0 failed" in line for line in ends) and " ... FAILED" not in text
    if name == "check-vx.txt":
        lines = text.splitlines()
        return len(lines) == LIFE_CHECKS and all(line.startswith("PASS ") for line in lines)
    return bool(text.strip())


def check_texts(directory):
    """What is wrong with the texts beside the runs, and how many there are."""
    wrong, count = [], 0
    for index in sorted(Path(directory).rglob(TEXTS)):
        if not index.read_text().strip():
            wrong.append(f"{index.parent.name}/{TEXTS}, which names nothing,")
        for line in index.read_text().splitlines():
            name, wanted = line.split("\t")
            file, count = index.parent / name, count + 1
            if not file.exists() or hashlib.sha256(file.read_bytes()).hexdigest() != wanted or not shows(name, file.read_text(errors="replace")):
                wrong.append(f"{file.parent.name}/{name}")
    return wrong, count


def in_no_index(directory):
    """Files that no index names: a run whose line was taken out leaves them.
    The runs of 28 December have a program and digests of their own."""
    left = []
    own = {file.parent for file in Path(directory).rglob(OWN_CHECK)}
    for at in sorted({file.parent for file in files_of(directory)}):
        if own & {at, *at.parents}:
            continue
        named = {line.split("\t")[0] for name in (INDEX, TEXTS) if (at / name).exists() for line in (at / name).read_text().splitlines()}
        left += [f"{at.name}/{file.name}" for file in sorted(at.iterdir()) if file.is_file() and file.name not in (INDEX, TEXTS, NOT_INDEXED)
                 and file.name not in named and file.name.split(".")[0] not in named]
    return left


def files_of(directory):
    return sorted(file for file in Path(directory).rglob("*") if file.is_file() and LEFT_BY_PYTHON not in file.parts)


def sealed():
    """Every file of the evidence with its digest, as `shasum -c` reads it."""
    return "".join(f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.relative_to(SEAL.parent)}\n" for file in files_of(ROOT))


def broken_seal():
    """The files that are not those the seal names, or not as they were."""
    then, now = (set(text.splitlines()) for text in (SEAL.read_text() if SEAL.exists() else "", sealed()))
    return sorted({line.split("  ", 1)[-1] for line in then ^ now})


def check(directory):
    wrong = runs = 0
    for index in sorted(Path(directory).rglob(INDEX)):
        for line in index.read_text().splitlines():
            name, status, wanted = line.split("\t")
            lines, result = reading(index.parent / name)
            print(f"\n{index.parent.name}/{name}")
            report.show(lines, result)
            runs += 1
            if result.status != status or digest(index.parent / name) != wanted:
                wrong += 1
                print("NOT AS IT WAS PACKED")
    bad_texts, count = check_texts(directory)
    astray = in_no_index(directory)
    unsealed = broken_seal() if Path(directory).resolve() == ROOT else []
    for what, names in (("NOT AS EVIDENCE.sha256 HAS IT", unsealed), ("NOT AS IT WAS PACKED, OR DOES NOT SHOW IT", bad_texts), ("IN NO INDEX", astray)):
        for name in names:
            print(f"{name}: {what}")
    print(f"\n{runs} runs read again, {wrong} not as they were packed; {count} other texts, {len(bad_texts)} not as they should be; {len(astray)} files in no index; {len(unsealed)} not as sealed")
    return 1 if wrong or bad_texts or astray or unsealed or not runs else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["pack"] and len(sys.argv) > 3:
        pack(sys.argv[2], sys.argv[3:])
    elif sys.argv[1:2] == ["texts"] and len(sys.argv) > 3:
        texts(sys.argv[2], sys.argv[3:])
    elif sys.argv[1:] == ["seal"]:
        SEAL.write_text(sealed())
    elif sys.argv[1:2] == ["check"]:
        sys.exit(check(sys.argv[2] if len(sys.argv) > 2 else ROOT))
    else:
        sys.exit(__doc__)
