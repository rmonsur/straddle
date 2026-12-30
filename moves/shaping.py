"""Whether what the servers may send each other is as slow as asked, and how
much of it went that way."""
import re

UNITS = {"bit": 1, "kbit": 10**3, "mbit": 10**6, "gbit": 10**9}
# `limit` in moves/steps.sh puts what goes to the other server in this class.
ASK = "tc -s class show dev ens4 classid 1:20"


def bits(rate):
    found = re.fullmatch(r"([\d.]+)([a-z]+)", rate.lower())
    return float(found[1]) * UNITS[found[2]] if found and found[2] in UNITS else None


def is_as_asked(rate, said):
    found = re.search(r"\brate (\S+)", said)
    if rate == "off":
        return found is None
    return found is not None and bits(rate) is not None and bits(found[1]) == bits(rate)


def sent(said):
    """The bytes the class has carried so far; None when there is no such class."""
    found = re.search(r"\bSent (\d+) bytes", said)
    return int(found[1]) if found else None
