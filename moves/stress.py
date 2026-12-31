"""What stress-ng says of a machine that moved while it wrote memory. It checks
what it wrote as it goes, and tells the result at its end."""
import re

from workload import Found

FAILED = re.compile(r"\bfail(?:ed)?: \[|corrupt|bit error", re.I)


def numbers(pattern, text):
    return re.findall(pattern, text, re.M)


def ended(text):
    return bool(numbers(r"^exit \d+\s*$", text))


def check(before, after):
    """`before` was read when it ran and nothing had been moved, `after` once it had ended."""
    found = Found()
    boots, exits = numbers(r"^boot (\S+)\s*$", after), numbers(r"^exit (\d+)\s*$", after)
    if not re.search(r"^began\s*$", before, re.M) or ended(before):
        found.unshown.append("that stress-ng ran when the move was asked for")
    if FAILED.search(after) or any(status != "0" for status in exits):
        found.wrong.append("stress-ng found memory that is not as it left it, or did not end well")
    if len(set(boots)) > 1 or len(exits) > 1:
        found.wrong.append("the machine started again")
    passed = numbers(r"passed: \d+: vm \((\d+)\)", after)
    if len(exits) != 1 or len(boots) != 2 or passed != ["4"]:
        found.unshown.append("that stress-ng ended and found all of its memory right")
    rates = numbers(r"\] vm +(\d+) +([\d.]+)", after)
    if not found.wrong and not found.unshown:
        found.lines.append(f"stress-ng: 4 of 4 programs ended and found their memory right{f', {rates[0][0]} steps in {float(rates[0][1]):.0f} s' if rates else ''}")
        found.lines.append(f"  the machine's boot {boots[0][:8]} is the same as before")
    return found
