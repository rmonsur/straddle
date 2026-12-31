"""The order of the second announced benchmark, from a number that nobody could
know beforehand.

    plan_second.py ROUND RANDOMNESS > second.tsv

Three blocks. In each, every workload has every build once, and over the three
blocks each build of a workload is once first, once second and once third. Runs
without a move stand at a place that is drawn. After the blocks comes a sweep:
one program at four speeds, with late pages off and on. This needs no network.
"""
import sys

from plan import ARMS, EARLIEST, NO_MOVE, SPREAD, drawn, written

# The database is on the other server than its client from the start, as it is
# after a move, and nothing moves.
APART = "apart"
RATE = "1gbit"
WORKLOADS = {"pgbench": (NO_MOVE, APART), "writers": (NO_MOVE,), "stress": ()}
BLOCKS = 3
SWEEP = "sweep"
# MB/s that the four programs of the sweep write together. The network carries about 118.
LOADS = (60, 90, 120, 180)
SWEPT = ("off", "on")
COLUMNS = ("slot", "block", "workload", "rate", "arm", "load", "seed", "after_s")



def turned(of, workload, block):
    """The builds of a workload in one block: one drawn order, begun at another place in each."""
    order = sorted(ARMS, key=lambda arm: of(workload, "arms", arm))
    first = sorted(range(len(ARMS)), key=lambda at: of(workload, "begin", at))[block]
    return [*order[first:], *order[:first]]


def slots(beacon, randomness):
    """All slots, in the order they are to run in."""
    def of(*parts):
        return drawn(beacon, randomness, "second", *parts)

    def slot(block, workload, arm, load, *moment):
        seed, after = (int(of(what, *moment)[:7], 16) for what in ("seed", "moment"))
        return dict(zip(COLUMNS, (of("slot", block, workload, arm, load)[:12], block, workload, RATE, arm, load, 1 + seed, EARLIEST + after % SPREAD)))

    planned = []
    for block in range(BLOCKS):
        for workload in sorted(WORKLOADS, key=lambda name: of("workload", block, name)):
            arms = turned(of, workload, block)
            for control in WORKLOADS[workload]:
                arms.insert(int(of("place", block, workload, control)[:8], 16) % (len(arms) + 1), control)
            planned += [slot(block + 1, workload, arm, "full", block, workload) for arm in arms]
    swept = sorted(((load, arm) for load in LOADS for arm in SWEPT), key=lambda pair: of(SWEEP, *pair))
    return planned + [slot(SWEEP, "writers", arm, load, SWEEP, load) for load, arm in swept]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.stdout.write(written(slots(*sys.argv[1:]), COLUMNS))
