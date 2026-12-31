# The second announced benchmark

The [first one](benchmark.md) had one run of each kind, moves that began later than drawn, and builds that came in the same order in every block. This one is made to do better in those three. The rules are written before the order is drawn, and the ledger names the commit that has them.

**It is still our own.** We made the plan, we rent the servers, and we run it. Nobody else watches as it runs. It does not count as an independent run, and its results are kept apart from the first one's, which stay as they are.

## What is different

| The first one | This one |
|---|---|
| One run of each kind | Three blocks, each with every build once |
| `stock`, `off`, `on` in that order in all blocks, by chance | Over the three blocks each build of a workload is once first, once second and once third |
| Moves began at least 2 to 34 s late, and when exactly was not kept | All is ready before the load is let go. The first server asks for the move itself, by its own clock, and writes down when |
| A laptop without a network lost the end of a run | What `vx` said and when stays on that server until it is read |
| Memory written by our program and by PostgreSQL | Also by [stress-ng](https://github.com/ColinIanKing/stress-ng), which is not ours and checks what it wrote |
| One speed of writing | A sweep over four |
| pgbench's database ended up on another server than its client, and nothing showed what that alone does | A run in which it is there from the start, and nothing moves |

## What is not

- **The client of pgbench is on the first server**, beside the database until that moves. A third server would keep them apart. We have two.
- Two servers of one kind, in one zone, on one evening or two.
- Three runs of each kind show a range and no more. We make no claim of statistical significance.
- virtax is 0.1.23, on which our change is built. There are newer releases, and we have not measured them.

## The question

Over 1 Gbit/s, can a machine be moved while it writes, how long does that take, and what do its programs feel? With 0.1.23 as released (`stock`), with our build and late pages off (`off`), and with them on (`on`).

## The runs

All are over 1 Gbit/s: 44 in all.

| Workload | Runs in each block | Blocks |
|---|---|---|
| `pgbench`: PostgreSQL 17, scale 100, 16 connections, 4 threads, 300 s, and one client beside it with ten numbered orders a second | stock, off, on, `none`, `apart` | 3 |
| `writers`: our four programs, which rewrite 4 GiB and check every page | stock, off, on, `none` | 3 |
| `stress`: stress-ng, `--vm 4 --vm-bytes 4g --vm-keep --vm-method rand-set --verify`, for 360 s | stock, off, on | 3 |
| `writers`, held to 60, 90, 120 and 180 MB/s | off, on | once, after the blocks |

In `none` and `apart` nothing moves. In `apart` the database is on the second server from the start, and its client on the first.

**The sweep is a look, not a test.** One run for each point. The network carries about 118 MB/s, so somewhere near that late pages should begin to matter. We expect both builds to move below it, and only `on` above it.

**The order**, the seeds and the second of each move come from one round of [drand](https://drand.love) that the ledger names before it exists. `bench/plan_second.py` turns it into `bench/second.tsv`. In one block all runs of a workload have the same second, from 60 to 90 s after the load began.

**The ledger** is `second.jsonl` on the branch [`ledger`](https://github.com/rmonsur/straddle/tree/ledger). A line is pushed before a run is set up, and one when it ended. A run that began is not begun again under its name.

## What we knew before

We tried the tools once, on 31 December, in five runs that do not count: `stress` with `on` moved with late pages after 76 s, and with `off` was called off after 223 s. The sweep's 120 MB/s with `on` moved with late pages after 77 s. `pgbench` with `on` moved the ordinary way after 42 s. In `apart` it did more transactions a second than in the run that moved, so the place of the database matters. All moves were asked for within 0.02 s of their time. The runs are kept, and will be in the evidence under `trial/`. We changed neither the workloads nor the rules after them.

So we expect `stock` and `off` to call off `writers` and `stress`, `on` to move them, and no gain from late pages for `pgbench`.

The servers stop by themselves after four hours, so the series takes two or three sittings. The ledger notes each stop. A sitting ends between two runs, by the clock and not by a result.

## When a run counts

The words for an end are [those of the first one](benchmark.md#what-was-fixed-before). `vx` has 300 s to answer. A move that was asked for more than a second off its time is kept and shown, and its times are left out of the medians. So are those of a run beside which another machine ran.

stress-ng tells only at its end whether its memory was right, so a run of it is read then. It is wrong if stress-ng found one bit changed or did not end well, or if the machine started again. It is not shown if it did not say so for all four of its programs.

## What will be told

Fixed before the draw, and made by `python3 moves/second.py` from the evidence:

1. **How many moves ended**, of three, for each workload and build. All runs that began count, also those that are incomplete.
2. For the moves that ended: when `vx` answered, how long the machine stood still, and when the last page came. Each run, the median, and the range.
3. For `writers`: the longest time without a write, beside the run of the same block in which nothing moved.
4. For `pgbench`: transactions a second and the slowest 1 %, from the second of the move to the end, as a share of `none` in the same block. `apart` is shown the same way, so that what the place of the database does can be told from what the move does.
5. For the sweep: which of the eight ended, and how.

What is against us is told as well: any wrong page, any lost order, and any run in which `on` does worse than `stock` or `off`.

If the time is over before all have run, the rest is written down as not run. The last thing to run is the sweep.
