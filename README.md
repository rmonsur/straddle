**[For judges · Watch the demo, inspect the runs and find the code](https://rmonsur.github.io/straddle/docs/)**

# Straddle · Post-copy live migration for Virtax

**The VM is running on the new host. Can you reboot the old one?**

**Not yet.** In [one recorded drain](https://youtu.be/Poxyvzi9Fm8?t=80), the VM needed memory from the old host for **32 seconds after Virtax reported “drained.”** Straddle held the reboot until the last page arrived. The host’s boot ID changed. The VM’s stayed the same.

[Watch the 2:48 demo](https://youtu.be/Poxyvzi9Fm8) · **[Watch the uncut Terminal run (3:51)](https://rmonsur.github.io/straddle/terminal-drain.mp4)** · [Explore the recorded drain](https://rmonsur.github.io/straddle/) · [Try it locally](#try-it-locally) · [Inspect all 135 runs](evidence/README.md)

Straddle is a fork of Virtax 0.1.23 for compute platform teams rolling out kernel updates one host at a time. A single VM can block the rollout by rewriting memory as fast as the network copies it. In one stock test, `vx node drain` was still trying after 37 aborted moves, 882 GiB sent and 2 hours 18 minutes.

We changed the worker and host kernel module so the VM can resume on the destination while memory is still in transit. The worker fetches pages the guest touches first and copies the rest in the background. This is **post-copy migration**. It’s opt-in.

## Six migrations finished under sustained writes. Stock Virtax finished none.

We ran each workload three times per build on a 1 Gbit/s link. These are the full-load migrations from the [44-run benchmark](docs/benchmark-2.md#what-came-out).

| Workload | Stock 0.1.23 | Fork, post-copy off | Fork, post-copy on |
|---|---:|---:|---:|
| Four processes rewriting 4 GiB | 0/3 | 0/3 | **3/3** |
| stress-ng | 0/3 | 0/3 | **3/3** |
| PostgreSQL with pgbench | 3/3 | 3/3 | 3/3 |

All nine pgbench moves finished with ordinary pre-copy. For the six moves that needed post-copy, `vx` returned in 75.8–76.6 seconds. The source released the VM’s memory **112.7–114.3 seconds** after each request.

The six completions used **48.4% less traffic** between hosts than the same fork’s six aborts, 77.12 GiB versus 149.33 GiB. We [calculated this after the runs](docs/efficiency.md). The longest gap between writes rose from 373 to 802 ms.

**The trade-off is a second failure point.** For 37–38 seconds after resuming, the guest needed both hosts. Losing either before the last page can lose the VM.

## What happens if the source worker dies mid-switch?

The cluster commits the VM’s new placement. A few milliseconds later the source worker records the decision on disk. Kill the process between those writes and its replacement sees only “prepared”. How does it know the guest still needs those pages?

On a [separate controller branch](docs/drain-proposal.md), the cluster records the memory dependency and the placement in one operation. A replacement worker reads that record and resumes serving pages. The cluster waits for the destination to confirm the last page before it reports the source as drained.

![Log replay of trial 004825. A new worker starts at 3.1 s. Requests still fail at 5.3 s. The last page arrives at 44.3 s and the cluster first reports drained at 44.4 s.](docs/recovery.gif)

[Replay from trial 004825](docs/recovery.mp4) · Both hosts stayed up. We reconstructed this scene from the worker and cluster logs.

Ten drains passed. Three included a worker kill in that gap, three a kill just after the switch, three a forced host reset after “drained”, and one had no fault. The guest stayed up and every page check passed. The three kills in the gap caused write stalls of 8, 10 and 14 seconds. **An eleventh drain was incomplete.** In that fourth attempt to kill the worker in the gap, our network setup caused a 524-second stall.

## One Linux VM across two hosts

In a [separate experiment](docs/straddle.md#seen-from-both-servers), each host ran one vCPU. Two VMMs shared memory in 4 KiB pages. The guest counted primes 1.62–1.75 times as fast with both vCPUs as with one. On a single host, the same comparison gave 1.94–1.96 times. File compression slowed down across hosts.

## Try it locally

```sh
git clone --depth 1 https://github.com/rmonsur/straddle.git
cd straddle
./scripts/try
```

On Linux or macOS with Rust via rustup and Python 3.9+, two processes exchange pages over encrypted loopback TCP. They check 120,000 increments and 2,000 messages. The command then checks the archived Virtax runs. Cargo may download dependencies on first use.

For the recordings alone, use `./scripts/try --replay` with Python. For a **live VM migration**, [prepare two workers](docs/setup.md) and run `scripts/check-move 1gbit`. This changes network shaping on both workers.

## Watch the controller wait for memory

[Watch the full Terminal run · 3:51](https://rmonsur.github.io/straddle/terminal-drain.mp4) · [Transcript](docs/terminal-drain.txt) · [Shell script](docs/live-drain.sh.txt)

We ran `vx node drain two` while four processes rewrote memory in a 6 GiB VM. The recording shows the entire run at normal speed, cropped to macOS Terminal.

- [**1:40 · The VM has moved.**](https://rmonsur.github.io/straddle/terminal-drain.mp4#t=100) The VM runs on `one`. Worker `two` still lists it under `owesMemoryTo` and remains `draining`.
- [**2:18 · The dependency clears.**](https://rmonsur.github.io/straddle/terminal-drain.mp4#t=138) Worker `two` reports `drained`. The script checks again before requesting a reboot.
- [**3:42 · Compare the boot IDs.**](https://rmonsur.github.io/straddle/terminal-drain.mp4#t=222) The host changes from `a9bfa212` to `4e6a2b68`. The guest keeps boot ID `e261f351` and writer run `e224c086`. All four counters advance.

Each row combines consecutive placement and node queries. This run and the [earlier 3:42 recording](https://rmonsur.github.io/straddle/live-drain.mp4) ([transcript](docs/live-drain.txt)) are extra controller trials outside the 135 archived runs. The 32-second wait in the main demo came from a separate shutdown-guard trial.

## Check the footage against the logs

![Terminal recording of the source waiting for memory, rebooting and returning with a different boot ID. The guest keeps running.](docs/excerpt.gif)

[15-second excerpt](docs/excerpt.mp4) · Trial `133646`, accelerated up to 12× with 98 seconds omitted. The [full demo](docs/straddle.mp4) shows recorded terminal output for Postgres, the reboot and the split VM. The opening and worker kill are log replays.

- [1:20 · Host reboot](https://youtu.be/Poxyvzi9Fm8?t=80). The host changed from `8e9d3c10` to `369dfd6c`. The guest kept boot ID `ec75a446` and writer run `10685733`. Its writers read back 80 GiB after migration began and found no wrong pages.
- [1:36 · Worker kill](https://youtu.be/Poxyvzi9Fm8?t=96). The replacement process started after 3.1 seconds. Requests still failed at 5.3 seconds. The logs do not identify the first successful request.

```sh
python3 moves/report.py evidence/2026-12-30-second/drain/drain-1230-133646-1gbit-reboot
python3 moves/owed.py --again evidence/2027-01-02-owed/owed-0102-004825-1gbit-between
```

## Which build ran?

The fork opens on [`entry` at `3c516ffc9`](https://github.com/rmonsur/virtax-straddle/tree/3c516ffc92127b8b3e4e69d778fc27ce27403015), the build we benchmarked. It guards orderly shutdown locally. The controller trials used [`drain-obligation` at `92f823e80`](https://github.com/rmonsur/virtax-straddle/tree/92f823e8089b07160d7463775076b9e71d793dc8). [Compare the controller changes](https://github.com/rmonsur/virtax-straddle/compare/3c516ffc92127b8b3e4e69d778fc27ce27403015...92f823e8089b07160d7463775076b9e71d793dc8).

Virtax holiday hackathon · Team lead [@rmonsur](https://github.com/rmonsur) · [Build records and limits](#8-limitations-and-disclosures)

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

A platform SRE patching a worker pool drains each host, reboots it, checks its health and returns it to service. With post-copy, VM placement alone no longer tells that engineer when to reboot. The source can still hold the only copy of a page.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/servers-late-dark.svg">
  <img alt="Two open servers joined by a cable. The machine runs on server one, and most of its memory is still on server two." src="docs/img/servers-late-light.svg">
</picture>

**Figure 1.** In the middle of a move that finishes. The machine already runs on server one, and the chips in green are where its memory is. [Move through a recorded one](https://rmonsur.github.io/straddle/).

### 1.1 What may fail

In our tests a temporary network interruption or a worker restart stalled the guest until it could fetch pages again. A host failure can destroy the only copy of a missing page. [Failure handling](docs/moves.md#when-something-breaks) depends on the build and the point at which the fault occurs.

## 2. Why virtax calls a move off

Virtax copies memory while the VM runs. Each subsequent round copies pages the guest changed during the previous round. Once the remaining set is small, Virtax pauses the guest for the final copy. If the set stays large even after Virtax slows the vCPUs, it [aborts the move](https://docs.virtax.dev/internals/machines-and-points#move). The VM keeps running on the source.

Pausing the VM to transfer the last 4 GiB over 1 Gbit/s would leave it unable to respond for more than half a minute.

## 3. Method

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/late-move-dark.svg">
  <img alt="Server one sends memory in rounds, then the processors' state and a list of missing pages. The machine runs on server two, waits for page 7 and gets it at once. All others follow, and server one may let go." src="docs/img/late-move-light.svg">
</picture>

**Figure 2.** A move that finishes. The green bar is where the machine runs.

### 3.1 Late pages

At the switch, the source sends vCPU state and a list of missing pages. The destination kernel module marks those pages before resuming the guest. If a vCPU touches one, the module blocks that vCPU while the worker requests the page and the surrounding 64 KiB. Four concurrent requests fetch the rest in the background.

**A late copy must never overwrite a newer guest write.** A demand fetch and a background fetch can deliver the same page. The kernel accepts a copy only while the page is still marked missing.

### 3.2 When it is used

Both workers must support post-copy. Enable it with `move_late = true`. The [worker policy](https://github.com/rmonsur/virtax-straddle/blob/3c516ffc92127b8b3e4e69d778fc27ce27403015/worker/bin/src/work/late/rule.rs) switches if Virtax would abort the move. It also switches when a normal or throttled round would follow, at least 90% of the previous backlog remains and copying the remainder would take over a second at the measured rate.

### 3.3 When the old server is free

On `entry`, the cluster checks placement alone. The source worker delays orderly shutdown for up to 15 minutes while it serves missing pages. On [the controller branch](docs/drain-proposal.md), the destination confirms completion for the specific migration attempt. A stale confirmation cannot release a different attempt.

### 3.4 How a run is judged

The checker matches both workers’ events to the same move, checks their order and verifies the guest workload. Missing evidence produces `INCOMPLETE`. Regression tests remove or change individual observations and check that the altered runs cannot pass.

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

Four programs rewrite 4 GiB as fast as they can, about 580 MB/s, and check every page they wrote. We tried each of the three builds three times, starting a fresh VM for every attempt.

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

### 4.7 Three balanced blocks at 1 Gbit/s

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

Prime counting shares little memory. In a single compression test the split guest took 31.1 s on both processors and 9.7 s on one. A build ran on the first host during that test. [docs/straddle.md](docs/straddle.md) has how it works and every limit we know.

## 6. What it achieves, and what comes next

The worker and kernel module let a drain finish under sustained writes. The controller branch also gives operators a way to see which VM still depends on the host. Bringing that change upstream would require integrating the cluster rules with newer Virtax releases. We still need independent runs on other hardware, simultaneous migrations and longer tests.

## 7. Related work

QEMU supports post-copy migration. [GiantVM](https://github.com/GiantVM) and TidalScale have run a guest across hosts. Our contribution is integrating these ideas with Virtax’s worker, host memory module, VMM and cluster state.

## 8. Limitations and disclosures

- **Both hosts must stay up until the last page arrives.** In the six full-load writer and stress-ng moves on January 1, that took 37–38 seconds after the guest resumed. A shutdown guard can delay an orderly reboot. It cannot prevent a power failure.
- **The benchmark branch can report “drained” too soon.** A source worker killed after the cluster commits placement but before it records the dependency locally can also lose track of outstanding pages. We identified that risk in code and did not inject this fault on that branch.
- **[The controller branch](docs/drain-proposal.md) records both changes together.** Ten drains passed, including three kills in that interval and three forced resets after “drained”. One additional trial was incomplete. This branch has had less testing and its cluster cannot downgrade to a released Virtax version.
- **Post-copy only covers memory.** If the network cannot keep up with disk writes, Virtax can still abort the migration and leave the VM running on the source.
- We ran the tests on two virtualized hosts. Digests detect changes to the archived files. Independent replication still requires a cluster.
- The first announced benchmark has one run for each case, and its moves began later than its rules said. The second has three. That shows a range, and no statistical significance.
- The controller trials were built from a checkout of this repository that had changes not yet committed. [What the records say of that build](docs/drain-proposal.md#which-build-it-was).
- All is measured with virtax 0.1.23. There are newer releases, and we have not measured them.
- For 14 of the runs, that no other machine ran beside them is our word, and not in the data.
- The seven misconfigured 30 December runs remain in `spoiled/`. We excluded them from the performance tables. The separate 2 January series also contains one incomplete drain.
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
