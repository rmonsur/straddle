"""Runs in a machine that moves: PROCS processes each rewrite MIB of memory as
fast as they can, and check first that every block is as it was left. A page
that was lost on the way, or came as an older one, is told as BAD."""
import mmap
import os
import time

BLOCK = 1 << 20
SAYS_EVERY = 1.0


def block(turn, who, at):
    word = turn.to_bytes(4, "little") + who.to_bytes(2, "little") + (at // BLOCK).to_bytes(2, "little")
    return word * (BLOCK // len(word))


def bad_pages(found, wanted):
    page = mmap.PAGESIZE
    return [at // page for at in range(0, BLOCK, page) if found[at:at + page] != wanted[at:at + page]]


def write(who, size, run):
    memory = mmap.mmap(-1, size, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
    turn = checked = bad = done = 0
    longest = 0.0
    said = before = time.monotonic()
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
            done += BLOCK
            now = time.monotonic()
            longest, before = max(longest, now - before), now
            if now - said >= SAYS_EVERY:
                rate = done / (now - said) / 1e6
                print(f"{time.time():.2f} run {run} writer {who} turn {turn} {rate:.0f} MB/s longest {longest * 1e3:.0f} ms "
                      f"checked {checked >> 30} GiB bad {bad}", flush=True)
                said, done, longest = now, 0, 0.0


def main():
    # Another run after a move means that the machine started again.
    run = os.urandom(4).hex()
    procs, size = int(os.environ["PROCS"]), int(os.environ["MIB"]) << 20
    for who in range(1, procs):
        if os.fork() == 0:
            return write(who, size, run)
    write(0, size, run)


main()
