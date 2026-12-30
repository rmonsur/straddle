"""Breaks something while pages still come, and says when and whether it did."""
import re

import servers

WORKERS = "tcp -m multiport --ports 7202,7203,7402,7403"
CUT_SECONDS = 10
KINDS = ("cut", "restart-target", "restart-source")
NOW = "$(date -u +%Y-%m-%dT%H:%M:%S.%6NZ)"
PROCESS = "echo process $(systemctl show virtax-worker -p MainPID --value)"
# The machine runs on the new server, by that server's own journal.
RUNS = ("for _ in $(seq 900); do sudo journalctl -u virtax-worker --after-cursor '{cursor}' -o cat --no-pager | "
        "grep -F 'a moved machine runs here, as it was told' | grep -qF '{machine}' && echo runs && break; sleep 0.3; done")
# What the journal of either side says once no page is to come any more.
OVER = {"target": "every page of the moved machine is here", "source": "the worker the machine moved to needs nothing more"}
HAPPENED = {"cut": "dropped", "restart-target": "process", "restart-source": "process"}


def deed(kind):
    if kind != "cut":
        return f"{PROCESS}; echo began {NOW}; sudo systemctl restart virtax-worker; echo ended {NOW}; {PROCESS}"
    # The server that is cut off ends the cut itself, whatever happens here.
    each = "for chain in INPUT OUTPUT; do sudo iptables {} $chain -p " + WORKERS + " -j DROP; done"
    return (f"echo began {NOW}; {each.format('-I')}; sleep {CUT_SECONDS}; "
            f"dropped=$(sudo iptables -nvxL | awk '/DROP/ && /multiport/ {{n += $1}} END {{print n + 0}}'); "
            f"{each.format('-D')}; echo ended {NOW}; echo dropped $dropped")


def command(kind, side, cursor, machine):
    """The deed, unless the last page has come: whether one is still to come is
    asked in the server's journal just before."""
    return (f"if sudo journalctl -u virtax-worker --after-cursor '{cursor}' -o cat --no-pager | grep -F '{OVER[side]}' | grep -qF '{machine}'; "
            f"then echo over; else echo pending; {deed(kind)}; fi")


def told(kind, on, said, status):
    """What the server's answer shows of the fault."""
    words = {name: re.findall(rf"^{name} (\S+)$", said, re.M) for name in ("began", "ended", "process", "dropped")}
    did = words["dropped"] and int(words["dropped"][0]) > 0 if kind == "cut" else len(set(words["process"])) == 2
    began, ended = ((words[name] or [""])[0] for name in ("began", "ended"))
    return {"kind": kind, "on": on, "pending": bool(re.search("^pending$", said, re.M)), "began": began, "ended": ended,
            HAPPENED[kind]: words[HAPPENED[kind]], "status": status, "happened": bool(began and ended and did) and status == 0}


def happen(kind, record, cursors):
    """Waits until the machine runs on its new server, and then has it happen."""
    side = {"cut": "target" if record["to"] == "two" else "source", "restart-target": "target", "restart-source": "source"}[kind]
    on = record["to"] if side == "target" else record["from"]
    said, _ = servers.on(record["to"], RUNS.format(cursor=cursors["target"], machine=record["machine"]))
    if "runs" not in said.split():
        return {"kind": kind, "on": on, "happened": False, "why": "the machine was not seen to run on its new server"}
    return told(kind, on, *servers.on(on, command(kind, side, cursors[side], record["machine"])))
