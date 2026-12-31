"""Runs in a machine that moves: PROCS processes each rewrite MIB of memory as
fast as they can, and check first that every block is as it was left. Every page
holds who wrote it, in which turn and where, so a page that was lost, came as an
older one, or lies in another's place is told as BAD."""
import mmap
import os
import time

BLOCK = 1 << 20
SAYS_EVERY = 1.0
# With GATE nothing is written until this file is there.
GO = "/tmp/go"
PAGES = BLOCK // mmap.PAGESIZE
WORDS = mmap.PAGESIZE // 8


def block(turn, who, at):
    first = at // mmap.PAGESIZE
    marks = (turn.to_bytes(4, "little") + ((who << 24) | (first + page)).to_bytes(4, "little") for page in range(PAGES))
    return b"".join(mark * WORDS for mark in marks)


def bad_pages(found, wanted):
    page = mmap.PAGESIZE
    return [at // page for at in range(0, BLOCK, page) if found[at:at + page] != wanted[at:at + page]]


def wait_for_go():
    while os.environ.get("GATE") and not os.path.exists(GO):
        time.sleep(0.01)


def write(who, size, boot, run, pace):
    """`pace` is how many bytes a second it may write once its memory is full, 0 for all it can."""
    memory = mmap.mmap(-1, size, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
    turn = checked = bad = done = 0
    longest = 0.0
    said = before = due = time.monotonic()
    while True:
        turn += 1
        for at in range(0, size, BLOCK):
            if turn > 1:
                wanted, found = block(turn - 1, who, at), memory[at:at + BLOCK]
                if found != wanted:
                    pages = bad_pages(found, wanted)
                    bad += len(pages)
                    print(f"BAD writer {who} turn {turn} block {at // BLOCK} pages {pages[:4]}", flush=True)
                checked += BLOCK
            memory[at:at + BLOCK] = block(turn, who, at)
            if pace and turn > 1:
                due = max(due + BLOCK / pace, time.monotonic() - SAYS_EVERY)
                time.sleep(max(0.0, due - time.monotonic()))
            done += BLOCK
            now = time.monotonic()
            longest, before = max(longest, now - before), now
            if now - said >= SAYS_EVERY:
                rate = done / (now - said) / 1e6
                print(f"{time.time():.2f} boot {boot} run {run} writer {who} turn {turn} {rate:.0f} MB/s longest {longest * 1e3:.0f} ms "
                      f"checked {checked >> 30} GiB bad {bad}", flush=True)
                said, done, longest = now, 0, 0.0


def main():
    # Another boot or run after a move means that the machine started again.
    with open("/proc/sys/kernel/random/boot_id") as boot_id:
        boot = boot_id.read().strip()
    run = os.urandom(4).hex()
    procs, size = int(os.environ["PROCS"]), int(os.environ["MIB"]) << 20
    pace = float(os.environ.get("MB_S") or 0) * 1e6 / procs
    wait_for_go()
    for who in range(1, procs):
        if os.fork() == 0:
            return write(who, size, boot, run, pace)
    write(0, size, boot, run, pace)


if __name__ == "__main__":
    main()
