"""Writes down what was begun and how it ended, in a branch of its own that is
pushed line by line, so that a run that has a line cannot be left out later without a trace.

    ledger.py FILE EVENT [NAME=VALUE...]     adds a line, commits it, pushes it
    ledger.py FILE check                     whether each line follows the one before

Every line holds the digest of the line before. When GitHub got a line is for
GitHub to say; the time in it is this computer's.
"""
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

FIRST = "0" * 64
OPENS, CLOSES = "START", "END"
# For ten minutes: nothing is begun while its line cannot be pushed.
PUSHES, PAUSE = 60, 10


def digest(line):
    return hashlib.sha256(line.encode()).hexdigest()


def added(text, event, fields, utc):
    """The line that follows `text`."""
    lines = text.splitlines()
    return json.dumps({"n": len(lines), "event": event, "utc": utc, **fields, "before": digest(lines[-1]) if lines else FIRST})


def broken(text):
    """What is not right with a ledger."""
    wrong, before, begun, ended = [], FIRST, [], []
    for at, line in enumerate(text.splitlines()):
        told = json.loads(line)
        if told["before"] != before or told["n"] != at:
            wrong.append(f"line {at} does not follow the one before")
        before = digest(line)
        {OPENS: begun, CLOSES: ended}.get(told["event"], []).append(told.get("slot"))
    wrong += [f"{slot} was begun more than once" for slot in sorted(set(begun)) if begun.count(slot) > 1]
    wrong += [f"{slot} has no end" for slot in begun if slot not in ended]
    return wrong + [f"{slot} ended and never began" for slot in ended if slot not in begun]


def publish(file, message):
    def git(*words):
        subprocess.run(["git", "-C", str(file.parent), *words], check=True, stdout=subprocess.DEVNULL)
    git("add", file.name)
    git("commit", "--quiet", "-m", message)
    for left in reversed(range(PUSHES)):
        try:
            return git("push", "--quiet", "origin", "HEAD")
        except subprocess.CalledProcessError:
            if not left:
                raise
            time.sleep(PAUSE)


def main():
    file, event = Path(sys.argv[1]).resolve(), sys.argv[2]
    text = file.read_text() if file.exists() else ""
    if event == "check":
        wrong = broken(text)
        print("\n".join(wrong) or f"{len(text.splitlines())} lines, each after the other, and every run that began has an end")
        return 1 if wrong else 0
    fields = dict(word.split("=", 1) for word in sys.argv[3:])
    line = added(text, event, fields, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    with open(file, "a") as out:
        out.write(line + "\n")
    print(line, flush=True)
    publish(file, f"docs(ledger): {event} {fields.get('slot', '')}".strip())
    return 0


if __name__ == "__main__":
    sys.exit(main() if len(sys.argv) > 2 else __doc__)
