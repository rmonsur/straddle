"""Shows one move as it happens: where the machine runs, the rounds of the move,
and how its programs get on: the orders a second that the client of its database
has confirmed, or how fast its programs write memory.

    watch.py MACHINE CLIENT FROM TO TITLE     `scripts/demo` starts it; CLIENT
                                              is `-` for a machine of writers

Everything it shows is said by the workers' own logs or read from the client.
It ends some seconds after the move did.
"""
import queue
import re
import subprocess
import sys
import textwrap
import threading
import time
from dataclasses import dataclass, field

DRAWS_EVERY = 0.2
BEFORE_THE_MOVE = 10
AFTER_THE_MOVE = 12
MOST_ROUNDS = 6
WIDTH = 74
BARS = " ▁▂▃▄▅▆▇█"
BOLD, DIM, GREEN, RED, BLUE, END = "\033[1m", "\033[2m", "\033[32m", "\033[31m", "\033[36m", "\033[0m"
# Its own clock, since what it says may come here in bursts.
CLIENT_SAYS = "while :; do echo $(cut -d' ' -f1 /proc/uptime) $(wc -l < /tmp/orders); sleep 0.2; done"
WROTE = re.compile(r"(\d+\.\d+) boot \S+ run \w+ writer (\d+) turn \d+ (\d+) MB/s .* checked (\d+) GiB bad (\d+)")
SERVERS = {"one": "dev", "two": "dev2"}


@dataclass
class Seen:
    began: float = field(default_factory=time.monotonic)
    at: str = ""
    rounds: list = field(default_factory=list)
    held_ms: str = ""
    coming: int = 0
    runs: bool = False
    came: str = ""
    off: str = ""
    ended: float = 0.0
    orders: int = 0
    rates: list = field(default_factory=list)
    counted: tuple = (0.0, 0)
    writers: dict = field(default_factory=dict)


def follow(command, name, lines):
    stream = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
    threading.Thread(target=lambda: [lines.put((name, line)) for line in stream.stdout], daemon=True).start()
    return stream


def number(name, line):
    found = re.search(rf'\b{name}="?(\d+)', line)
    return int(found[1]) if found else 0


def take_worker(seen, line, to):
    if "a round of the move went straight" in line:
        seen.rounds.append((number("round", line), number("sent_bytes", line) >> 20, number("ms", line) / 1000,
                            number("left_bytes", line) >> 20))
    elif "runs here before all of its memory came" in line:
        seen.coming = number("bytes", line) >> 20
    elif "a moved machine runs here, as it was told" in line:
        seen.at, seen.runs = to, True
    elif "every page of the moved machine is here" in line:
        seen.came = f"all here after {number('took_ms', line) / 1000:.0f} s"
        seen.ended = time.monotonic()
    elif "the machine moved and runs there" in line:
        seen.held_ms = str(number("held_ms", line))
        seen.ended = seen.ended or (0.0 if seen.coming else time.monotonic())
    elif "the move is called off" in line:
        seen.off, seen.ended = line.split("called off: ")[1].split(" id=")[0], time.monotonic()


def take_orders(seen, line):
    now, _, written = line.partition(" ")
    if not written.strip().isdigit():
        return
    now, orders = float(now), int(written) // 2  # An order, and how long it took.
    then, before = seen.counted
    if now > then > 0:
        seen.rates.append((orders - before) / (now - then))
    seen.orders, seen.counted = orders, (now, orders)


def take_writers(seen, line):
    said = WROTE.search(line)
    if not said:
        return
    who, rate, checked, bad = (int(said[part]) for part in (2, 3, 4, 5))
    seen.writers = {**seen.writers, who: (rate, checked, bad)}
    if who == 0:
        seen.rates.append(sum(rate for rate, _, _ in seen.writers.values()))


def graph(rates):
    """The bars, and the highest rate since the start: they are drawn against it,
    also once it is out of sight, so that a machine slowed down looks slower."""
    # Two readings to a column: a column is some 0.4 s.
    pairs = [sum(rates[at:at + 2]) / 2 for at in range(len(rates) % 2, len(rates), 2)]
    top = max([*pairs, 1])
    return "".join(BARS[max(round(rate / top * 8), 1 if rate else 0)] for rate in pairs[-WIDTH:]), top


def boxes(at, what, client):
    here = {name: f"{GREEN}{BOLD}{what:^32}{END}" if at == name else " " * 32 for name in SERVERS}
    return [f"  {'server one':^32}      {'server two':^32}",
            f"  ┌{'─' * 32}┐    ┌{'─' * 32}┐",
            f"  │{here['one']}│    │{here['two']}│",
            f"  │{client:^32}│    │{'':32}│",
            f"  └{'─' * 32}┘    └{'─' * 32}┘"]


def progress(seen):
    lines = [f"  round {n + 1}: {sent:5} MiB sent in {took:4.1f} s, and {left:5} MiB written meanwhile"
             for n, sent, took, left in seen.rounds[-MOST_ROUNDS:]]
    if seen.off:
        return [*lines, f"  {RED}{BOLD}called off:{END}", *(f"    {part}" for part in textwrap.wrap(seen.off, WIDTH - 4)[:3])]
    if seen.runs and seen.coming:
        lines.append(f"  {GREEN}{BOLD}it runs on server {seen.at}{END}; {seen.coming} MiB were still to come as it began"
                     + (f", {seen.came}" if seen.came else ""))
    if seen.held_ms:
        lines.append(f"  it was held still for {seen.held_ms} ms")
    return lines


def account(seen, top):
    if not seen.writers:
        return [f"  {DIM}orders a second, {top:.0f} at most{END}",
                f"  {BOLD}{seen.orders:,}{END} orders confirmed over one connection"]
    checked, bad = (sum(writer[part] for writer in seen.writers.values()) for part in (1, 2))
    return [f"  {DIM}MB a second its programs write, {top:.0f} at most{END}",
            f"  {BOLD}{checked:,} GiB{END} read back and checked, {BOLD}{bad}{END} pages wrong"]


def draw(seen, title, has_client):
    line, top = graph(seen.rates)
    what, client = ("[ Postgres ]", "client") if has_client else ("[ 4 programs, 4 GiB ]", "")
    rows = [f"  {BOLD}{title}{END}   {DIM}{time.monotonic() - seen.began:4.0f} s{END}", "", *boxes(seen.at, what, client), "", *progress(seen)]
    rows += [""] * (17 - len(rows))
    rows += [f"  {BLUE}{line}{END}", *account(seen, top)]
    sys.stdout.write("\033[H" + "".join(f"{row}\033[K\n" for row in rows) + "\033[J")
    sys.stdout.flush()


def main():
    machine, client, source, to, title = sys.argv[1:6]
    has_client = client != "-"
    log = ["scripts/dev", "run", "sudo journalctl -u virtax-worker -f -n 0 -o cat | sed -u 's/\\x1b\\[[0-9;]*m//g' | grep --line-buffered " + machine]
    lines, seen = queue.Queue(), Seen(at=source)
    streams = [follow(["env", f"STRADDLE_SERVER={server}", *log], "worker", lines) for server in SERVERS.values()]
    vx = ["scripts/cluster", "vx", "machine"]
    streams.append(follow([*vx, "exec", client, "--", "sh", "-c", CLIENT_SAYS] if has_client
                          else [*vx, "logs", machine, "--follow", "--tail", "4"], "programs", lines))
    take_programs = take_orders if has_client else take_writers
    sys.stdout.write("\033[2J\033[?25l")
    asked = None
    try:
        while not seen.ended or time.monotonic() - seen.ended < AFTER_THE_MOVE:
            while not lines.empty():
                name, line = lines.get()
                take_programs(seen, line) if name == "programs" else take_worker(seen, line, to)
            if asked is None and time.monotonic() - seen.began > BEFORE_THE_MOVE:
                asked = subprocess.Popen([*vx, "move", machine, "--to", to],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            draw(seen, title, has_client)
            time.sleep(DRAWS_EVERY)
    finally:
        sys.stdout.write("\033[?25h")
        for stream in streams:
            stream.terminate()


if __name__ == "__main__":
    main()
