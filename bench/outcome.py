"""How a run of the benchmark ended, in the words that were fixed beforehand.

    outcome.py LOG ARM

What happened is told from the journals and the programs first. Only then is
it held against the arm: late pages where they are off show a wrong setup.
"""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "moves"))
import record as rules
import report
import verdict
from journal import events, named

DONE = {verdict.LATE: "COMPLETE_LATE", verdict.ORDINARY: "COMPLETE_ORDINARY", verdict.ABORT: "POLICY_ABORT", verdict.STILL: "NO_MOVE"}


def outcome(record, source, target, result, found, arm):
    """The word, and whether the run's times may be compared."""
    ended = record["expected"] if record["expected"] == verdict.STILL else verdict.ended_as(record, source, target)
    if rules.wrong_builds({**record, "build": "stock" if arm == "none" else arm}, ended == verdict.LATE):
        return "INVALID_SETUP"
    if found.wrong or named("lost", source) or named("lost", target):
        return "LOSS_OR_CORRUPTION"
    if result.exit == 0:
        return DONE[ended]
    if ended == verdict.ABORT and result.status == verdict.FAIL:
        return "ABORTED_FOR_ANOTHER_REASON"
    return "INCOMPLETE"


def main():
    log, arm = Path(sys.argv[1]), sys.argv[2]
    record = report.record_of(log)
    if not record:
        print("outcome=INCOMPLETE why=no_record")
        return
    source, target = (events(report.text(log, side), record["machine"]) for side in ("source", "target"))
    word = outcome(record, source, target, report.report(log)[1], report.check(record, log), arm)
    whole = hashlib.sha256(b"".join(file.name.encode() + file.read_bytes() for file in sorted(log.parent.glob(f"{log.name}.*")))).hexdigest()
    timing = record.get("timing") or {}
    asked = f" asked_after_s={timing['load_s']}" if "load_s" in timing else ""
    print(f"outcome={word}{asked} comparable={'no' if rules.not_comparable(record) else 'yes'} vx_seconds={record.get('vx_seconds', '-')} files_sha256={whole}")


if __name__ == "__main__":
    main()
