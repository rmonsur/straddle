"""Takes the server of a machine of writers out of service, and keeps all that
shows how it went, for moves/report.py.

    drain.py MACHINE LOG RATE EXPECTED SECONDS [reboot]

EXPECTED is `late`, or `held-up` for a server that does not get rid of the
machine within SECONDS. With `reboot` the server starts again as soon as virtax
calls it drained; that must be the second one, as the first has the control
node. The server serves again after.
"""
import sys
import time

import attempt
import programs
import servers
import verdict

BACK_SECONDS = 420
HELD_FOR = "still needs pages from here"
# Not by `systemctl reboot`: there Ubuntu's own updates may hold it back for
# half a minute, in which the last pages could arrive by luck. As there,
# nothing that starts meanwhile, such as SSH, may call it off.
REBOOT = "date -u +%Y-%m-%dT%H:%M:%S.%6NZ; sudo systemctl start --no-block --job-mode=replace-irreversibly reboot.target"
STAMPS = "TZ=UTC sudo --preserve-env=TZ journalctl --no-pager -o short-iso-precise"


def stamp(line):
    """The time a journal line begins with, as the workers write theirs."""
    return line.split()[0].replace("+00:00", "Z") if line.split() else ""


def drain(server, patience):
    """Whether virtax called it drained, when by the server's own clock, and after how long."""
    began = time.monotonic()
    said, status = servers.vx("node", "drain", server)
    if status != 0:
        sys.exit(f"the server cannot be drained: {said}")
    while time.monotonic() - began < patience:
        if servers.asked("node", "get", server).get("membership") == "drained":
            return {"drained": servers.clock(server), "seconds": round(time.monotonic() - began)}
        time.sleep(1)
    return {"drained": "", "seconds": round(time.monotonic() - began)}


def ask_reboot(server):
    before = servers.boot(server)
    said, status = servers.on(server, REBOOT)
    return {"boot_before": before, "asked": (said.split() or [""])[0], "status": status}


def came_back(server, before):
    """The server's new boot, once it answers from one."""
    for _ in range(BACK_SECONDS // 5):
        said, status = servers.on(server, "cat /proc/sys/kernel/random/boot_id")
        if status == 0 and said.strip() not in ("", before):
            return said.strip()
        time.sleep(5)
    return ""


def is_alive(server):
    for _ in range(30):
        if servers.asked("node", "get", server).get("health") == "alive":
            return True
        time.sleep(2)
    return False


def tell_reboot(server, asked, since, kept):
    after = came_back(server, asked["boot_before"])
    if not after:
        return {**asked, "boot_after": "", "waited": [], "went_down": "", "came_up": "", "alive": False}
    said = kept.keep("hook", servers.read(server, f"{STAMPS} -u {servers.UNIT} --after-cursor '{since}' | grep -F '{HELD_FOR}'"))
    waited = [stamp(line) for line in said.splitlines() if line.strip()]
    # The last thing the old boot wrote, and the first of the new one.
    went_down, came_up = (next((stamp(line) for line in servers.read(server, f"{STAMPS} -b {which}").splitlines() if not line.startswith("--")), "")
                          for which in ("-1 -n 1", "0 | head -2"))
    return {**asked, "boot_after": after, "waited": waited, "went_down": went_down, "came_up": came_up, "alive": is_alive(server)}


def main():
    machine, log, rate, expected, patience = sys.argv[1:6]
    kept = attempt.Kept(log)
    record = attempt.begin(machine, rate, expected)
    server, program = record["from"], programs.Writers(machine)
    if "reboot" in sys.argv[6:] and server != "two":
        sys.exit("it runs on the first server: move it to the second")
    record.update(program=program.kind, reboot_asked="reboot" in sys.argv[6:], beside=servers.beside(machine))
    cursors = record["cursors"]
    kept.keep("before", program.read())
    print(f"{machine} runs on {server}, which is drained", flush=True)
    try:
        record["drain"] = drain(server, int(patience))
        record["vx_exit"] = 0
        print(f"drained: {record['drain']}", flush=True)
        if record["reboot_asked"] and record["drain"]["drained"]:
            record["reboot"] = tell_reboot(server, ask_reboot(server), cursors["source"], kept)
        record["expired"] = expected != verdict.HELD_UP and not attempt.settle(record, cursors, kept)
        attempt.finish(record, program, cursors, kept)
    finally:
        servers.vx("node", "undrain", server)


if __name__ == "__main__":
    main()
