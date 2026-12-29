"""Breaks something while pages still come, and says when and whether it did."""
import re

import servers

WORKERS = "tcp -m multiport --ports 7202,7203,7402,7403"
CUT_SECONDS = 10
KINDS = ("cut", "restart-target", "restart-source")
STAMP = "date -u +'began %Y-%m-%dT%H:%M:%S.%6NZ'"
PROCESS = "systemctl show virtax-worker -p MainPID --value"
# The machine runs on the new server, by that server's own journal.
RUNS = ("for _ in $(seq 900); do sudo journalctl -u virtax-worker --after-cursor '{cursor}' -o cat --no-pager | "
        "grep -F 'a moved machine runs here, as it was told' | grep -qF '{machine}' && echo runs && break; sleep 0.3; done")


def command(kind):
    if kind == "cut":
        # The server that is cut off ends the cut itself, whatever happens here.
        each = "for chain in INPUT OUTPUT; do sudo iptables {} $chain -p " + WORKERS + " -j DROP; done"
        return (f"{STAMP}; {each.format('-I')}; sleep {CUT_SECONDS}; "
                "echo dropped $(sudo iptables -nvxL | awk '/DROP/ && /multiport/ {n += $1} END {print n + 0}'); " + each.format("-D"))
    return f"echo process $({PROCESS}); {STAMP}; sudo systemctl restart virtax-worker; echo process $({PROCESS})"


def told(kind, on, said, status):
    """What the server's answer shows of the fault."""
    began = re.search(r"^began (\S+)$", said, re.M)
    processes = re.findall(r"^process (\d+)$", said, re.M)
    dropped = re.search(r"^dropped (\d+)$", said, re.M)
    happened = int(dropped[1]) > 0 if kind == "cut" and dropped else len(set(processes)) == 2
    return {"kind": kind, "on": on, "began": began[1] if began else "", "happened": bool(began) and happened and status == 0}


def happen(kind, record, cursors):
    """Waits until the machine runs on its new server, and then has it happen."""
    on = {"cut": "two", "restart-target": record["to"], "restart-source": record["from"]}[kind]
    said, _ = servers.on(record["to"], RUNS.format(cursor=cursors["target"], machine=record["machine"]))
    if "runs" not in said.split():
        return {"kind": kind, "on": on, "began": "", "happened": False}
    return told(kind, on, *servers.on(on, command(kind)))
