# Straddle: moving a virtax machine that is too busy to move

**Team lead:** [@rmonsur](https://github.com/rmonsur) · virtax holiday hackathon

- **Base:** [virtax](https://virtax.dev) 0.1.23 @ `5e2917f34`
- **Changed virtax, benchmarked:** [`entry` @ `3c516ffc9`](https://github.com/rmonsur/virtax-straddle/tree/3c516ffc92127b8b3e4e69d778fc27ce27403015)
- **Changed virtax, controller trials:** [`drain-obligation` @ `92f823e80`](https://github.com/rmonsur/virtax-straddle/tree/92f823e8089b07160d7463775076b9e71d793dc8), a branch of its own: [what it adds](https://github.com/rmonsur/virtax-straddle/compare/3c516ffc92127b8b3e4e69d778fc27ce27403015...92f823e8089b07160d7463775076b9e71d793dc8)
- **Evidence:** [evidence/](evidence/README.md), 135 recorded runs, sealed by `EVIDENCE.sha256`
- **Site for judges:** [rmonsur.github.io/straddle](https://rmonsur.github.io/straddle/)
- **Video:** [2 min 48 s](docs/straddle.mp4); the recovery replay starts at 1:31, and the worker is killed at 1:36

**Can you switch off a drained server?** In [one recorded drain](https://rmonsur.github.io/straddle/), the answer was **no for another 32 seconds**. The guest was already running elsewhere. Its last pages were still on the old worker. Straddle made an orderly reboot wait.

On 2 January we went further, [on a separate branch](docs/drain-proposal.md): **virtax's own cluster now says “drained” only after the last page.** Three times we cut the old server off 3 to 4 s after that, without shutting it down, and the guest ran on with no wrong page.

### We kill the old worker at the worst possible moment

![Server one's worker is killed after the cluster agreed that the machine runs on server two, and before the worker noted it. The cluster still names server one as needed. A new worker process is there after 3.1 s, the last refused request for pages is logged at 5.3 s, the last page comes at 44.3 s, and the cluster is first seen to say drained at 44.4 s.](docs/recovery.gif)

**The worker dies between the cluster's commitment and its own note of it, a gap of milliseconds. The cluster remembers for it.** A new worker starts, learns from the cluster that it still owes pages, and serves them. Server one is called drained only after the last one. In all three counted kills there the guest stayed up, and no wrong page was found. The price was a pause: the longest gaps between writes were 8, 10 and 14 s.

**The servers themselves stayed on. Losing either one before the last page can still lose the guest.**

*Replayed from the recorded logs of trial `004825`, the first of the three; it is not a screen recording. The new process is there at 3.1 s, and requests for pages are still refused until 5.3 s; when the first one succeeded is not in the logs. To hit the gap we stopped the worker and let it go on a millisecond at a time. A fourth such kill, whose network we had set up wrongly, is published as `INCOMPLETE`. [How it works, and all eleven drains](docs/drain-proposal.md) · [As a video](docs/recovery.mp4)*

### Try it locally

```sh
./scripts/try
```

From a checkout on Linux or macOS with Python 3.9+ and Rust via rustup. Two live processes share pages over loopback and check 120,000 increments and 2,000 messages. The command then verifies the recorded Virtax runs and prints the shutdown timeline and benchmark comparison. Cargo may download dependencies on the first run. No cloud account, root or KVM required.

For the recordings alone, run `./scripts/try --replay` with Python. For a **live VM migration** on a [prepared two-worker cluster](docs/setup.md), run `scripts/check-move 1gbit`. This changes network shaping on the test workers.

**[The 1 January benchmark](docs/benchmark-2.md)** · At 1 Gbit/s, all six sustained-write moves finished with late pages enabled. Stock and feature-off aborted all twelve. All nine pgbench moves finished by ordinary migration.

With late pages off, the same build left all six busy VMs on the source. With them on, it moved all six and ended their dependence on the source's memory within 115 seconds of each request. The six completions used **48.4% less measured peer traffic** than the six aborted attempts, including the late pages. [How we counted](docs/efficiency.md)

![Six matched pairs at 1 Gbit/s. With late pages the source released the guest's memory after 112.7 to 114.3 seconds. Without them the move was aborted after 213.7 to 222.1 seconds.](docs/img/source-release.svg)

*Three runs each with our writers and stress-ng, on two hosts running a fork of virtax 0.1.23. We computed the traffic and chose the 115-second mark after the runs. The longest writer gap at full load grew from 373 to 802 ms. Losing either host before the last page can lose the guest.*

![A terminal: virtax calls server two drained while pages still come from it. The server is told to start again, waits for the last page, goes down and comes back. The machine kept running on server one, and no page is wrong.](docs/excerpt.gif)

*15 seconds of the [film](docs/straddle.mp4), from trial `133646` of 30 December, shown up to 12 times faster and with 98 s left out before the last screen. Server two is drained, still serves pages, and starts again only after the last one. Both servers were up until then: losing either before that page would have lost the machine. [As a video](docs/excerpt.mp4).*

## Abstract

Virtax 0.1.23 copies memory while a VM runs. When the guest rewrites pages too quickly for the network, repeated copies can leave the worker unable to drain. One stock drain was still trying after 138 minutes and 37 aborted moves.

Straddle adds opt-in post-copy migration. The guest resumes at the destination and fetches the pages it touches first. In the 30 December writer tests the command returned in 84 seconds, the VM paused for about 150 ms and the last page arrived about 37 seconds after resumption. All four drains finished. In a separate PostgreSQL round trip we found all 253,128 confirmed orders.

**The cost is a period of dependence on both hosts.** Losing either host before the last page arrives can lose the VM. An orderly shutdown waits for those pages. We also tested a separate experiment that runs one Linux guest with a vCPU on each of two workers. We ran the tests ourselves on two rented servers.

## Contents

1. [Introduction](#1-introduction)
2. [Why virtax calls a move off](#2-why-virtax-calls-a-move-off)
3. [Method](#3-method)
4. [Results](#4-results)
5. [One machine on two servers](#5-one-machine-on-two-servers)
6. [What it achieves, and what comes next](#6-what-it-achieves-and-what-comes-next)
7. [Related work](#7-related-work)
8. [Limitations and disclosures](#8-limitations-and-disclosures)
9. [Reproducibility](#9-reproducibility)
10. [Platforms used](#10-platforms-used)

## 1. Introduction

Whoever runs servers has to take one out of service now and then: for an update, a repair, or a disk. Every machine on it has to move away first, and none of them should notice. virtax does this for most machines. It does not for the busiest, which are often the ones that matter most.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/servers-late-dark.svg">
  <img alt="Two open servers joined by a cable. The machine runs on server one, and most of its memory is still on server two." src="docs/img/servers-late-light.svg">
</picture>

**Figure 1.** In the middle of a move that finishes. The machine already runs on server one, and the chips in green are where its memory is. [Move through a recorded one](https://rmonsur.github.io/straddle/).

### 1.1 What may fail

While pages are still coming, the network may be cut and either worker may be started again: the machine waits, and goes on. A server that is shut down or restarted in the normal way waits until the last page has gone. A server that loses its power in that time takes the machine with it. [docs/moves.md](docs/moves.md#when-something-breaks) goes through each case.

## 2. Why virtax calls a move off

virtax copies the memory in rounds. Each round sends what was written during the one before it, and once little is left, the machine is held still for the rest. A machine that writes faster than the network carries never gets there: each round leaves as much as the last. virtax slows its processors, and when that does not help, [it calls the move off](https://docs.virtax.dev/internals/machines-and-points#move). The machine is safe, and stays where it was.

Holding it still for all that is missing would work as well. But 4 GiB over 1 Gbit/s take over half a minute, and nothing in the machine would answer in that time.

## 3. Method

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/late-move-dark.svg">
  <img alt="Server one sends memory in rounds, then the processors' state and a list of missing pages. The machine runs on server two, waits for page 7 and gets it at once. All others follow, and server one may let go." src="docs/img/late-move-light.svg">
</picture>

**Figure 2.** A move that finishes. The green bar is where the machine runs.

### 3.1 Late pages

When the rounds get nowhere, the old worker sends the processors' state and names every page that is still missing. The new server's kernel module marks these as late before the machine runs there. A processor that touches one is put to sleep. The worker asks for that page and the 64 KiB around it, and the processor goes on when it comes. Four calls fetch the rest at the same time, from where the machine waited last. A page is laid only while it is still late, so one that comes twice never overwrites what the machine wrote since.

### 3.2 When it is used

Only where virtax would call the move off, or where a round leaves at least nine tenths of what the one before it left. Every other move goes as before. It is off unless a worker's configuration says `move_late = true`.

### 3.3 When the old server is free

virtax calls a server drained once no machine runs on it. It does not know that one may still need pages from it. So the old worker now holds up a normal shutdown until the last page has gone, 15 minutes at most. The better place is virtax's control node. [On a branch of its own](docs/drain-proposal.md) we built that too: there the cluster itself calls a server drained only after the last page.

### 3.4 How a run is judged

A program reads what both servers logged and says `PASS` only if every step is there, by the right server, of this one move, and in order, and if the programs in the machine are right. If something does not show, it says `INCOMPLETE`. Tests take real runs, leave out or change one thing at a time, and want none of them to pass.

**Table 1.** What is new, and where.

| | |
|---|---|
| `worker/kernel/zig/Late.zig` in the fork | the host module: a page that is still coming, and whoever waits for it |
| `worker/bin/src/work/late/` in the fork | the worker: when to move this way, what to ask for first, and going on after a restart |
| `worker/vmm/src/vm/straddle/` in the fork | the VMM as one side of a machine on two servers |
| `src/` here | how the two sides agree on who holds a page, and their connection |
| `moves/`, `scripts/` here | the checks |

**Two revisions of the fork, and the default branch shows only the first:**

- **The benchmarks ran on [`entry` at `3c516ffc9`](https://github.com/rmonsur/virtax-straddle/tree/3c516ffc92127b8b3e4e69d778fc27ce27403015).** `git diff 5e2917f34 3c516ffc9` shows all that it changes in virtax.
- **The controller trials, and the recovery replay, ran on [`drain-obligation` at `92f823e80`](https://github.com/rmonsur/virtax-straddle/tree/92f823e8089b07160d7463775076b9e71d793dc8).** It is `entry` and [this difference](https://github.com/rmonsur/virtax-straddle/compare/3c516ffc92127b8b3e4e69d778fc27ce27403015...92f823e8089b07160d7463775076b9e71d793dc8): start with [the cluster's record](https://github.com/rmonsur/virtax-straddle/blob/92f823e8089b07160d7463775076b9e71d793dc8/cluster/src/apply/owed.rs) and [the worker's recovery](https://github.com/rmonsur/virtax-straddle/blob/92f823e8089b07160d7463775076b9e71d793dc8/worker/bin/src/work/late/obligation.rs).

## 4. Results

Measured on 30 December 2026 unless it says otherwise. Only what the servers send each other is slowed to the rate given, not the storage.

### 4.1 A machine too busy to move

Four programs rewrite 4 GiB as fast as they can, about 580 MB/s, and check every page they wrote. We moved it three times with each of three virtaxes, each time a new machine.

**Table 2.** Three moves each, over 1 Gbit/s.

| | virtax 0.1.23 | our build, late pages off | our build, late pages on |
|---|---|---|---|
| The move | called off, three of three | called off, three of three | **done, three of three** |
| `vx` answered after | 220 to 222 s | 221 s | 84 s |
| Held still | | | 0.15 to 0.16 s |
| The last page there, after it ran on the new server | | | 37 to 38 s |
| Longest a program could not write | 0.37 to 0.39 s | 0.34 to 0.37 s | 0.68 to 0.79 s |
| All programs together, in the slowest ten seconds | 77 to 80 MB/s | 79 to 81 MB/s | 38 to 74 MB/s |
| Wrong pages | 0 | 0 | 0 |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/chart-speed-dark.png">
  <img alt="Line chart of nine moves. All fall from about 580 MB/s when the move begins. With late pages the programs fall lowest, at about 84 seconds, and are back at full speed near 135 seconds. With virtax as released they are back only after 240 seconds." src="docs/img/chart-speed-light.png">
</picture>

**Figure 3.** A move slows the programs in every case, and ours more at its worst. It is also over sooner. virtax slows them for longer, and then has not moved them.

### 4.2 Taking the server out of service

virtax 0.1.23 had not drained the server after 2 h 18 min (28 December): it had called off 37 moves and sent 882 GiB for them. With late pages, four of four drains ended.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/chart-drain-dark.png">
  <img alt="Bar chart of four drains. virtax says drained after 93 to 96 seconds, and the machine needs the server for another 28 to 32 seconds." src="docs/img/chart-drain-light.png">
</picture>

**Figure 4.** The server is free 28 to 32 s after virtax calls it drained.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/drained-dark.svg">
  <img alt="Seconds after virtax said drained: told to restart at 7.1, the last page gone at 32.1, down at 34.5, back at 47.1." src="docs/img/drained-light.svg">
</picture>

**Figure 5.** Trial 133646, to scale. Three of the four times we told the server to restart while the machine still needed it. It waited each time, and the machine ran on.

### 4.3 A Postgres with a client

Postgres rewrites 3 GB of tables without a pause, while a client on the first server has one order after another confirmed over one connection.

![A Postgres moves to the other server while a client goes on ordering, shown four times faster](docs/move.gif)

**Figure 6.** Filmed, four times faster than it was.

**Table 3.** The database moves over 1 Gbit/s.

| | virtax 0.1.23 | with late pages |
|---|---|---|
| The move | called off after 204 s | done after 85 s, and all memory there 28 to 29 s later |
| Held still | | 0.14 s, and 0.15 s on the way back |
| Longest the client waited for an answer | 0.20 s | 0.44 s, and 0.46 s on the way back |
| The same before the move | 0.67 s | 0.31 s |
| Confirmed orders lost | 0 of 140,408 | 0 of 253,128, there and back |

The rewritten tables are `UNLOGGED`, to keep memory busy and not the disk; the orders are in an ordinary table. This shows that one client loses no confirmed order in a move, not what a crash would do.

### 4.4 Broken on purpose

**Table 4.** Something broke while pages were still coming. Every page arrived, none was wrong, and the machine did not start again.

| | Longest a program could not write |
|---|---|
| The connections between the workers cut for 10 s | 10.3 s |
| The new server's worker started again | 1.9 s |
| The old server's worker started again | 11.3 s |
| The old server drained and told to restart, three times | 0.7 to 0.8 s |

### 4.5 Where it gains little or nothing

Over 2.5 Gbit/s all three virtaxes move the machine of Table 2 the ordinary way in 44 to 45 s, and late pages are never used. A machine that writes only a little faster than the network carries gains little: on 28 December virtax moved a Postgres in 165 s by itself, where ours took 58 s one way and 160 s the other.

### 4.6 A benchmark announced beforehand

On 31 December we ran `pgbench` and the four programs again, by [rules](docs/benchmark.md) that were public first. The order came from a public random number, named before it existed, and every run is in a [public ledger](https://github.com/rmonsur/straddle/tree/ledger) from before it began. We ran it ourselves.

> **The moves began later than the draw said.** Setting up took longer than the drawn second. For the four programs over 1 Gbit/s the load had run for at least 89 s when we asked for the move, and not for 63. We kept every result, and did not write down the exact moment. The results show which moves ended under a steady load, and not what a move at that second does to speed. [More](docs/benchmark.md#where-we-did-not-keep-to-the-rules)

**Table 5.** One run each, and when `vx` answered.

| | virtax 0.1.23 | our build, late pages off | our build, late pages on |
|---|---|---|---|
| pgbench, 1 Gbit/s | moved, 50 s | moved, 50 s | moved, 51 s |
| Four programs, 1 Gbit/s | **`INCOMPLETE`** | called off, 221 s | **moved with late pages, 83 s** |
| &nbsp;&nbsp;an extra run, outside the draw | called off, 221 s | | |
| Four programs, 2.5 Gbit/s | moved, 46 s | moved, 44 s | moved, 44 s |

**The four programs moved only with late pages**, as on the day before: held still for 0.16 s, the last page 37 s after the machine ran there, no page wrong, and at most 0.92 s in which a program could not write. That is longer than any in Table 2.

**pgbench moved the ordinary way in all three**, and late pages were never used. In the four runs, one of them without a move, pgbench saw 2,243,174 transactions finish, and the history tables had as many rows, with every balance right. Each of another client's 19,810 confirmed orders was found by its number.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/chart-pgbench-dark.png">
  <img alt="Line chart of pgbench's transactions a second in four runs. The three that move stay near 1100 for about 25 seconds after the scheduled second, fall to between 570 and 740 at their lowest, and later run at about 1140 to 1420. The one that does not move stays between 970 and 1240." src="docs/img/chart-pgbench-light.png">
</picture>

**Figure 7.** pgbench in four single runs, counted from the scheduled second. The moves were asked for after it. The runs do not show that a move makes pgbench faster, nor that our build costs nothing: after a move the database is on another server than its client, which alone may change its speed.

The laptop that runs the checks lost its network while one run was being read, so that run is `INCOMPLETE`. Its log shows the move called off, and not after how long. We made one more like it at the end, outside the plan. The draw gave the same order in all three blocks, so a server that drifted could look like a difference.

### 4.7 A second one, with three blocks

That benchmark had one run of each kind, and moves that began late. So we made [another](docs/benchmark-2.md), in the night to 1 January: 44 runs, three blocks with each build once first, once second and once third, every move asked for by the server's own clock, and [stress-ng](https://github.com/ColinIanKing/stress-ng) beside our own programs. The rules and the analysis were public before the order was drawn. We ran this one ourselves as well.

**Table 6.** Three runs of each kind over 1 Gbit/s, and when `vx` answered.

| | virtax 0.1.23 | our build, late pages off | our build, late pages on |
|---|---|---|---|
| Four programs | called off, 3 of 3 | called off, 3 of 3 | **moved, 3 of 3: 76.5, 76.6, 76.3 s** |
| stress-ng | called off, 3 of 3 | called off, 3 of 3 | **moved, 3 of 3: 75.8, 76.2, 76.0 s** |
| pgbench | moved, 3 of 3: 43.4, 43.0, 42.0 s | moved, 3 of 3: 43.4, 42.5, 41.8 s | moved, 3 of 3: 43.4, 42.6, 42.0 s |

- **Integrity checks.** No writer or stress-ng check reported corruption. Across 15 pgbench runs, 5,107,127 client completions matched the total history row count, with zero reported balance discrepancies. All 49,209 separately confirmed order IDs appeared in their exports.
- **The price:** with late pages a program could not write for up to 0.80 s, and for 0.91 s once in the sweep, against 0.37 s where the move was called off. The machine needed both servers for 37 s.
- **pgbench took the ordinary path** in all nine moves. Within each block, the three builds were within 3% of each other in throughput. These runs cannot establish zero overhead.
- **Write-rate sweep.** Both builds moved the VM at 60 and 90 MB/s. At 90 MB/s the enabled build still fetched pages after resuming. Only the enabled build finished at 120 and 180 MB/s. These are single observations at each setting on a link carrying about 118 MB/s.

One move, stress-ng with virtax 0.1.23, was asked for 1.4 s late. It is counted, and its times are left out of the medians. [Every run, with its line in the ledger](https://rmonsur.github.io/straddle/docs/second-benchmark/).

**[What the last page cost](docs/efficiency.md).** By 115 seconds after each request, the source had released this guest's memory in all six full-load writer and stress-ng moves with late pages on. At that point the same fork with late pages off had logged three of six copy rounds in every run. It eventually aborted all six. In a post-hoc comparison the six completions used **48.4% less peer traffic** than the six aborts, including the final pages. Run `python3 moves/efficiency.py` to check the numbers.

## 5. One machine on two servers

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/split-guest-dark.svg">
  <img alt="vx starts a worker on each server. Each runs a VMM with the straddle engine, and pages pass between them, encrypted. One Linux guest spans both." src="docs/img/split-guest-light.svg">
</picture>

**Figure 8.** One Linux guest, with a processor and half of its memory on each server.

When a processor touches a page that the other server holds, the page comes over an encrypted connection. virtax's own `vx` starts such a machine, stops it and opens its console.

**Table 7.** Counting primes on two processors, against one. Three runs each.

| | |
|---|---|
| Ordinary virtax machine, one server | 1.94 to 1.96 times as fast |
| Machine on two servers | 1.62 to 1.75 times as fast |

This is no way to get more speed today. Primes are the best case; compressing files took 31.1 s on both processors, where one alone took 9.7 s. [docs/straddle.md](docs/straddle.md) has how it works and every limit we know.

## 6. What it achieves, and what comes next

A server with a machine on it that virtax cannot move can now be emptied and switched off, while the guest stays up. Next would be:

- **virtax's control node knows, in virtax itself.** [On a separate branch](docs/drain-proposal.md) the cluster already calls a server drained only once the last page has gone. In ten of ten live drains it did so, three of them with the old worker killed at the worst moment and three with the old server cut off as soon as it was called drained. It changes the rules all nodes agree on, so it would have to be fitted into virtax's newer ones.
- **Someone else's servers.** Other hardware, more machines at a time, and weeks in place of minutes.

## 7. Related work

Neither idea is new in itself. QEMU can finish a move this way, where it is called post-copy. [GiantVM](https://github.com/GiantVM) has spread one guest over several servers, and TidalScale sold a system that does. What is new is that virtax does both, and that late pages are built into virtax's own kernel module, which is where every machine's memory comes from.

## 8. Limitations and disclosures

- Until the last page has come, losing either server loses the machine. A normal shutdown waits for it. A cut in the power does not.
- In the build we measured, virtax still says “drained” too early, and a worker killed in one short moment, after the cluster agreed the switch and before it wrote down that it owes pages, loses the machine. [The separate branch](docs/drain-proposal.md) closes both. It is younger, ran far less, and its cluster cannot go back to a released virtax.
- A machine whose *disk* is written faster than the network carries is still called off, and runs on where it was.
- All runs are ours, on two servers that are virtual machines themselves. The digests show that a recording changed since it was packed, not how it was made.
- The first announced benchmark has one run for each case, and its moves began later than its rules said. The second has three. That shows a range, and no statistical significance.
- The controller trials were built from a checkout of this repository that had changes not yet committed. [What the records say of that build](docs/drain-proposal.md#which-build-it-was).
- All is measured with virtax 0.1.23. There are newer releases, and we have not measured them.
- For 14 of the runs, that no other machine ran beside them is our word, and not in the data.
- Seven runs were set up wrongly. They are kept in `spoiled/`, and no number here is from them.
- The machine on two servers has two processors, at most 3 GiB of memory and no network, and cannot be paused, moved or saved.

## 9. Reproducibility

**Run the tests** from the checkout. The Python runner discovers every test module, keeps its fixtures together and checks the total run count. Use `-v` for individual results or `-j 2` to limit Python workers.

```sh
./scripts/test --python   # Python tests only
./scripts/test            # Rust and Python suites concurrently
./scripts/test --full     # also replay evidence, verify pgbench logs and rehearse the ledger locally
```

The full run needs Git, Rust and Python. The separate Linux kernel checks still run with `scripts/test-linux` in Docker. CI also runs formatting and lint checks.

**Judge our recordings again.** It needs Python 3.9, and no server or network:

```bash
python3 moves/evidence.py check          # the verdict on every run since 30 December
shasum -c EVIDENCE.sha256                # no file changed since it was packed
python3 moves/pgbench_log.py check       # Figure 7 and its numbers, from pgbench's own log
python3 bench/rehearse.py                # the plan, the ledger and the runs of Table 5 fit together
python3 moves/second.py                  # Table 6 and every number of the second benchmark
python3 -m unittest discover moves       # runs with one thing changed must not pass
```

**Run it yourself.** [docs/setup.md](docs/setup.md) goes from two empty servers to both parts in about an hour, most of it building. Then:

```bash
scripts/check-move 1gbit                 # Table 2, one move, about four minutes
scripts/check-drain 1gbit                # Figure 4, one drain
scripts/check-postgres 1gbit             # Table 3
scripts/check-vx                         # section 5
scripts/compare 1gbit abort abort late 1 # the three virtaxes in turn; ends every machine that runs
```

**Table 8.** Pinned versions.

| | |
|---|---|
| virtax 0.1.23 | `5e2917f343511869346a308d7e0c051f359caeeb` |
| Changed virtax, as measured | `3c516ffc92127b8b3e4e69d778fc27ce27403015` |
| Changed virtax, controller trials | `92f823e8089b07160d7463775076b9e71d793dc8` |
| Straddle engine, controller trials | `e36dac32434f09988add07b48327f1e5d741001a+`; the `+` is [explained here](docs/drain-proposal.md#which-build-it-was) |
| Straddle engine, as measured | `d45407d0b0cfdac9f497703eff485bf3289c7d81` |
| Numbers behind the charts | `site/lib/data.json`, made by `moves/for_site.py` and compared by a test |

## 10. Platforms used

**Table 9.** Where each part ran.

| Platform | What ran there | Cost |
|---|---|---|
| Google Cloud, two `n2-standard-4` in one zone | every measured run | about $0.45 an hour for both |
| GitHub Actions | the tests here, and [those of the changed virtax](evidence/README.md#the-tests-of-the-changed-virtax) | none |
| GitHub Pages | the site for judges | none |

## Third-party materials and references

- [virtax](https://virtax.dev), which all of this changes, and [its documentation on moves](https://docs.virtax.dev/internals/machines-and-points#move)
- The site: [Fumadocs](https://www.fumadocs.dev), charts by [ChartGPU](https://github.com/ChartGPU/ChartGPU), the servers drawn with [anatomy](https://github.com/wheresryan22/anatomy), diagrams after [diagram-design](https://github.com/cathrynlavery/diagram-design)
- [drand](https://drand.love), for the order of the announced benchmarks
- [stress-ng](https://github.com/ColinIanKing/stress-ng), which writes and checks memory in the second of them
- [Noise](https://noiseprotocol.org), through the `snow` library, for the connection in section 5

## Licence

Apache License 2.0 (`LICENSE`). The patch to the guest's kernel, `guest/*.patch`, is under GPL-2.0-only, as Linux is. `site/figures/kit/` is anatomy's, under the MIT licence beside it.
