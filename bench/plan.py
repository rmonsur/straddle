"""Which build moves when, from a number that nobody could know beforehand.

    plan.py ROUND RANDOMNESS > plan.tsv

ROUND is a round of drand's public randomness beacon that was announced before
it came, RANDOMNESS what it gave: https://api.drand.sh/public/ROUND. All arms
of a block have the same seed and the same moment of the move. After the
review's own proposal of a schedule. This needs no network.
"""
import hashlib
import sys

ARMS = ("stock", "off", "on")
NO_MOVE = "none"
# (workload, what the network carries, whether one more run is made without a move)
BLOCKS = (("pgbench", "1gbit", True), ("writers", "1gbit", True), ("writers", "2500mbit", False))
EARLIEST, SPREAD = 60, 31
COLUMNS = ("slot", "workload", "rate", "arm", "seed", "after_s")


def drawn(*parts):
    return hashlib.sha256("/".join(map(str, parts)).encode()).hexdigest()


def slots(beacon, randomness):
    """All slots, in the order they are to run in."""
    planned = []
    for block, (workload, rate, has_still) in enumerate(BLOCKS):
        def of(*parts):
            return drawn(beacon, randomness, block, *parts)
        arms = sorted((*ARMS, *([NO_MOVE] if has_still else [])), key=of)
        seed, after = 1 + int(of("seed")[:7], 16), EARLIEST + int(of("moment")[:8], 16) % SPREAD
        planned += [dict(zip(COLUMNS, (of("slot", arm)[:12], workload, rate, arm, seed, after))) for arm in arms]
    return planned


def written(planned, columns=COLUMNS):
    return "".join("\t".join(map(str, row)) + "\n" for row in (columns, *(slot.values() for slot in planned)))


def read(text):
    head, *rows = [line.split("\t") for line in text.splitlines()]
    return [dict(zip(head, row)) for row in rows]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.stdout.write(written(slots(*sys.argv[1:])))
