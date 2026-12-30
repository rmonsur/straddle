"""Shows one `scripts/check-drain RATE reboot` as it happens: where the machine
runs, what virtax calls its old server, what that server still waits for, and
that it started again.

    watch_drain.py MACHINE RATE     `scripts/demo drain` starts it

The times are those at which this computer heard of each thing; the check that
runs beneath keeps the servers' own, and its verdict is shown at the end.
"""
import queue
import subprocess
import sys
import time

import servers
import watch
from watch import BLUE, BOLD, DIM, END, GREEN, RED

STAYS = 10
WAITS = "server two shuts down, but waits: it still has pages"
LAST, DOWN = "the last page is on server one", "server two goes down"
SAID = (("a moved machine runs here, as it was told", "the machine runs on server one"),
        ("still needs pages from here", WAITS),
        ("every page of the moved machine is here", LAST),
        ("the worker the machine moved to needs nothing more", "server two gives the memory back"))
LOG = ["scripts/dev", "run", "sudo journalctl -u virtax-worker -f -n 0 -o cat | sed -u 's/\\x1b\\[[0-9;]*m//g' | grep --line-buffered -e 'still needs pages from here' -e "]
# Every line it reads comes from the server itself; the last boot said is the one it is in.
BOOTS = ("while :; do STRADDLE_SERVER=dev2 scripts/dev run "
         "'while :; do echo boot $(cat /proc/sys/kernel/random/boot_id); sleep 1; done' 2> /dev/null; echo silent; sleep 2; done")
MEMBER = ("while :; do scripts/cluster vx node get two --json 2> /dev/null | "
          "python3 -c 'import json,sys; print(json.load(sys.stdin).get(\"membership\"))' 2> /dev/null; sleep 1; done")


class Seen:
    def __init__(self):
        self.began, self.asked = time.monotonic(), 0.0
        self.at, self.member, self.boot, self.first_boot, self.silent = "two", "serving", "", "", False
        self.told, self.verdict, self.ended = [], [], 0.0

    def has_told(self, words):
        return words in [said for _, said in self.told]

    def tell(self, words):
        if not self.has_told(words):
            self.told.append((time.monotonic() - self.asked, words))


def take_member(seen, line):
    said = line.strip()
    if seen.asked and said == "drained" and seen.member != "drained":
        seen.tell(f"{BOLD}virtax calls server two drained{END}")
    if said and said != "None":
        seen.member = said


def take_boot(seen, line):
    word, _, boot = line.strip().partition(" ")
    if word == "silent":
        # Logins end as the shutdown begins, long before the server is off.
        if seen.first_boot and seen.member == "drained":
            seen.tell(DOWN if seen.has_told(LAST) else WAITS)
        seen.silent = True
        return
    seen.first_boot = seen.first_boot or boot
    if boot != seen.first_boot:
        seen.tell(f"server two is up again: boot {seen.first_boot[:8]} was, {boot[:8]} is")
    seen.boot, seen.silent = boot, False


def take_log(seen, line):
    for words, shown in SAID:
        if words in line:
            seen.at = "one" if "runs here" in words else seen.at
            seen.tell(shown)


def take_check(seen, line):
    line = line.rstrip()
    if "which is drained" in line:
        seen.asked = time.monotonic()
        seen.tell("vx node drain two")
    if line in ("PASS", "FAIL", "INCOMPLETE"):
        seen.verdict = [*seen.verdict, f"{GREEN if line == 'PASS' else RED}{BOLD}{line}{END}"]
        seen.ended = time.monotonic()
    elif line.strip().startswith(("writers:", "longest", "the machine's boot")):
        seen.verdict = [*seen.verdict, line.strip()]


TAKES = {"member": take_member, "boot": take_boot, "log": take_log, "check": take_check}


def stands(seen):
    """What server two is, and the colour to say it in."""
    if not (seen.silent and seen.member == "drained"):
        return seen.member, ""
    return ("down", RED) if seen.has_told(DOWN) else ("shutting down, and waits", BLUE)


def draw(seen):
    words, colour = stands(seen)
    member = f"{colour}{words:<32}{END}"
    rows = [f"  {BOLD}A server is drained, and starts again at once{END}   {DIM}{time.monotonic() - seen.began:4.0f} s{END}", "",
            *watch.boxes(seen.at, "[ 4 programs, 4 GiB ]", ""), f"  {'':38}{member}", "",
            f"  {DIM}seconds since virtax was asked, when this computer heard of it{END}",
            *(f"  {when:4.0f} s  {what}" for when, what in seen.told), "", *(f"  {line}" for line in seen.verdict)]
    sys.stdout.write("\033[H" + "".join(f"{row}\033[K\n" for row in rows) + "\033[J")
    sys.stdout.flush()


def main():
    machine, rate = sys.argv[1:3]
    if servers.machine(machine)["on"] != "two":
        sys.exit("the machine must be on the second server: move it there first")
    lines, seen = queue.Queue(), Seen()
    follow = [LOG[0], LOG[1], LOG[2] + machine]
    streams = [watch.follow(["env", f"STRADDLE_SERVER={name}", *follow], "log", lines) for name in servers.SERVERS.values()]
    streams += [watch.follow(["bash", "-c", loop], name, lines) for name, loop in (("boot", BOOTS), ("member", MEMBER))]
    check = watch.follow(["scripts/check-drain", rate, "reboot"], "check", lines)
    sys.stdout.write("\033[2J\033[?25l")
    try:
        while not seen.ended or time.monotonic() - seen.ended < STAYS:
            if check.poll() not in (None, 0) and lines.empty() and not seen.ended:
                break
            while not lines.empty():
                name, line = lines.get()
                TAKES[name](seen, line)
            draw(seen)
            time.sleep(watch.DRAWS_EVERY)
    finally:
        sys.stdout.write("\033[?25h")
        for stream in streams:
            stream.terminate()
    return check.wait()


if __name__ == "__main__":
    sys.exit(main())
