# The second announced benchmark

The [first one](benchmark.md) had one run of each kind, moves that began later than drawn, and builds that came in the same order in every block. This one is made to do better in those three. The rules are written before the order is drawn, and the ledger names [the commit that has them](https://github.com/rmonsur/straddle/blob/b0e62513c1c8b0180a1cd94cfd1bec09433435a6/docs/benchmark-2.md). [What came out](#what-came-out) was added after the last run.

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

## What came out

Added on 1 January 2027, after the last run. Everything above is as it was before the draw, but for the links at the top. All 44 slots ran, in three sittings, in the order of the plan. The servers were stopped and started again after the 20th and after the 42nd. The tables are what `python3 moves/second.py` prints: first the median, and in brackets each block's.

**Only late pages moved a machine that writes without a pause.** `on` moved all six, `stock` and `off` called off all twelve. That holds for stress-ng as it does for our own programs.

| Workload | Build | Moved | Ends | vx answered, s | Stood still, ms | Last page after, s |
| --- | --- | --- | --- | --- | --- | --- |
| writers | stock | 0 of 3 | POLICY_ABORT, POLICY_ABORT, POLICY_ABORT | - | - | - |
| writers | off | 0 of 3 | POLICY_ABORT, POLICY_ABORT, POLICY_ABORT | - | - | - |
| writers | on | 3 of 3 | COMPLETE_LATE, COMPLETE_LATE, COMPLETE_LATE | 76.5 (76.5 / 76.6 / 76.3) | 166 (166 / 144 / 166) | 37.1 (37.8 / 37.1 / 36.9) |
| stress | stock | 0 of 3 | POLICY_ABORT, POLICY_ABORT, POLICY_ABORT | - | - | - |
| stress | off | 0 of 3 | POLICY_ABORT, POLICY_ABORT, POLICY_ABORT | - | - | - |
| stress | on | 3 of 3 | COMPLETE_LATE, COMPLETE_LATE, COMPLETE_LATE | 76.0 (75.8 / 76.2 / 76.0) | 149 (153 / 149 / 139) | 37.4 (37.7 / 37.4 / 36.8) |
| pgbench | stock | 3 of 3 | COMPLETE_ORDINARY, COMPLETE_ORDINARY, COMPLETE_ORDINARY | 43.0 (43.4 / 43.0 / 42.0) | 53 (53 / 59 / 45) | - |
| pgbench | off | 3 of 3 | COMPLETE_ORDINARY, COMPLETE_ORDINARY, COMPLETE_ORDINARY | 42.5 (43.4 / 42.5 / 41.8) | 59 (59 / 59 / 63) | - |
| pgbench | on | 3 of 3 | COMPLETE_ORDINARY, COMPLETE_ORDINARY, COMPLETE_ORDINARY | 42.6 (43.4 / 42.6 / 42.0) | 65 (66 / 52 / 65) | - |

**The price is a longer wait.** With `on` a program could not write for up to 0.80 s, and for 0.91 s once in the sweep. Where the move was called off it was up to 0.37 s, and where nothing moved 0.03 s. And until the last page had come, 37 s after the machine ran on the new server, losing either server would have lost it.

| writers | Longest without a write, ms |
| --- | --- |
| stock | 350 (342 / 350 / 350) |
| off | 365 (365 / 342 / 373) |
| on | 736 (736 / 640 / 802) |
| none | 27 (25 / 27 / 28) |

**All nine pgbench moves used ordinary migration.** Within each block the three builds were within 3% of one another in throughput. With three observations per build we cannot establish equivalence.

| pgbench | Transactions a second | 99 % within, ms | Speed, % of none | 99 %, % of none | Longest, ms |
| --- | --- | --- | --- | --- | --- |
| stock | 1035 (1035 / 1034 / 1151) | 34.7 (35.4 / 34.7 / 33.8) | 92 (92 / 92 / 103) | 95 (93 / 95 / 102) | 741 (716 / 1617 / 741) |
| off | 1032 (1018 / 1032 / 1175) | 35.7 (36.0 / 35.7 / 33.2) | 92 (91 / 92 / 105) | 97 (94 / 97 / 101) | 607 (661 / 607 / 548) |
| on | 1029 (1029 / 1022 / 1180) | 36.0 (36.3 / 36.0 / 33.9) | 92 (92 / 91 / 106) | 98 (95 / 98 / 103) | 649 (624 / 649 / 718) |
| none | 1119 (1122 / 1119 / 1115) | 36.7 (38.1 / 36.7 / 33.0) | 100 (100 / 100 / 100) | 100 (100 / 100 / 100) | 298 (275 / 298 / 322) |
| apart | 1136 (1135 / 1136 / 1359) | 30.6 (30.6 / 31.0 / 26.0) | 102 (101 / 102 / 122) | 80 (80 / 84 / 79) | 267 (267 / 281 / 239) |

In the first two blocks the runs that moved did about 8 % less than the one that did not, and in the third 3 to 6 % more. There `apart` did 22 % more than `none`, against 1 or 2 % before. So the second server did better by this database in the third block than in the first two. The servers had been stopped and started in between. We do not know whether that is why. Three blocks do not show what a move costs pgbench, only that the builds differ little.

**The sweep.** At 60 and 90 MB/s both builds moved the machine. At 120 and 180 MB/s only late pages did, in 76 to 77 s, and the other build called the move off after 213 to 214 s. That is as we had expected before the draw.

| MB/s | Build | End | vx answered, s | Longest without a write, ms |
| --- | --- | --- | --- | --- |
| 60 | off | COMPLETE_ORDINARY | 84.9 | 477 |
| 60 | on | COMPLETE_ORDINARY | 85.5 | 600 |
| 90 | off | COMPLETE_ORDINARY | 185.4 | 435 |
| 90 | on | COMPLETE_LATE | 180.8 | 353 |
| 120 | off | POLICY_ABORT | 213.5 | 372 |
| 120 | on | COMPLETE_LATE | 76.5 | 905 |
| 180 | off | POLICY_ABORT | 213.4 | 372 |
| 180 | on | COMPLETE_LATE | 76.4 | 731 |

At 90 MB/s `on` ended with late pages too. The last copy round left 136 MiB dirty. By the switch the destination needed 141 MiB, which arrived within 1.3 s of resuming. The command took 181 s with late pages enabled and 185 s with them off. We ran each case once.

**Integrity checks.** The writers reported no incorrect pages. All four stress-ng workers passed verification in each of nine runs. Over the 15 runs of pgbench 5,107,127 transactions finished, the databases held as many, and every balance added up. All of the other client's 49,209 confirmed orders were there by their numbers.

## Where it did not go as planned

- **One move was late.** `2ef3915928a4`, stress-ng with `stock` in the third block, was asked for 1.4 s after its second. As the rules say, it is kept and counted, and its times are left out. The move was called off after 222.2 s, as in the other two blocks. What held it up was not recorded. All other moves were asked for within 0.03 s.
- **The blocks are not alike in time.** The first two, but for `writers` in the second, were run in the first sitting, and the rest after the servers had been started again.

One thing we looked at only after we had the results, so take it as a remark: in its six minutes stress-ng took 18.2 to 18.9 million steps with `on` and 13.5 to 14.0 million where the move was called off. virtax slows a machine down to make its rounds close, and with late pages it need not.

## Look for yourself

All is in [evidence/2027-01-01-second/](../evidence/2027-01-01-second/), with the plan, the ledger, and the five runs of the trial under `trial/`. [The table on the site](https://rmonsur.github.io/straddle/docs/second-benchmark/) links each run to its line in the ledger and to its files. Without a server:

```bash
python3 moves/second.py                                  # all of the tables above
python3 moves/evidence.py check evidence/2027-01-01-second   # the verdict on each run
```

pgbench's own logs of these runs, with a line for each transaction, are not published. What is published of them is the count for each second, the summaries and what the database held. So their 99 % and longest times cannot be worked out again from here, as those of the [first announced benchmark](benchmark.md) can.
