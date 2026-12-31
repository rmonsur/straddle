"""The whole of the benchmark's bookkeeping without a server, in a directory
that is deleted after: announce, draw, every start and end, and the reading.

    python3 bench/rehearse.py

It takes the round and the ends of 31 December, writes them with bench/ledger.py
into a repository of its own that it also pushes to, and puts the table together
from that and the runs in evidence/. The published ledger is not touched, and
nothing is moved.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "moves")]
import plan
import series

OWN = ("n", "event", "utc", "before")


def git(at, *words):
    subprocess.run(["git", "-C", str(at), "-c", "init.defaultBranch=ledger", *words], check=True, stdout=subprocess.DEVNULL)


def a_ledger(at):
    """An empty one, in a repository that pushes to another beside it."""
    remote, work = at / "remote.git", at / "work"
    for directory, how in ((remote, ["--bare"]), (work, [])):
        directory.mkdir()
        git(directory, "init", "--quiet", *how)
    git(work, "remote", "add", "origin", str(remote))
    for name, said in (("user.name", "rehearsal"), ("user.email", "rehearsal@localhost"), ("commit.gpgsign", "false")):
        git(work, "config", name, said)
    return work / "ledger.jsonl"


def write(file, line):
    """As a person or bench/run does it, one command for each line."""
    words = [f"{name}={said}" for name, said in line.items() if name not in OWN]
    subprocess.run([sys.executable, str(HERE / "ledger.py"), str(file), line["event"], *words], check=True, stdout=subprocess.DEVNULL)


def main():
    then = [json.loads(line) for line in (series.ANNOUNCED / "ledger.jsonl").read_text().splitlines()]
    drawn = next(line for line in then if line["event"] == "PLAN")
    planned = plan.written(plan.slots(drawn["round"], drawn["randomness"]))
    with tempfile.TemporaryDirectory() as scratch:
        file = a_ledger(Path(scratch))
        for line in then:
            write(file, line)
        slots = [log.name.split("-")[1] for log in series.ANNOUNCED.glob("bench-*.json.gz")]
        wrong = series.broken(planned, file.read_text(), slots)
        for row in series.joined(planned, file.read_text()):
            print(f"{row['slot']}  {row['workload']:8} {row['rate']:9} {row['arm']:6} {row['outcome']}{'  (outside the plan)' if row['extra'] else ''}")
    print("; ".join(wrong) or f"{len(then)} lines written and pushed, and the plan, the ledger and the files fit together")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
