# straddle

Two things [virtax](https://virtax.dev) could not do with a running machine and two servers:

1. **Move a machine that is too busy to move.** virtax calls the move off when its programs write memory faster than the network carries. Ours finishes, and the programs in the machine keep running.
2. **Run one machine on both servers at once.** One Linux guest, with a CPU and half of its memory on each.

**[Watch it: 2 min 40 s](docs/straddle.mp4)**

Everything here was built during the virtax holiday hackathon, on top of virtax 0.1.23. The changed virtax is in [virtax-straddle](https://github.com/rmonsur/virtax-straddle).

## Moves that finish

virtax copies a machine's memory while it runs, and calls the move off when the machine writes faster than the network carries. [Its documentation](https://docs.virtax.dev/internals/machines-and-points#move) says so. We let the machine run on the other server before all of its memory is there. The pages it touches come first, the rest right after.

![A Postgres moves to the other server while a client goes on ordering, shown four times faster](docs/move.gif)

```mermaid
sequenceDiagram
    participant one as Server one
    participant two as Server two
    Note over one: the machine runs here
    one->>two: its memory, in rounds, while it runs
    Note over one,two: it writes faster than the rounds carry:<br/>virtax calls the move off here
    one->>two: its processors' state, and a list of the pages still to come
    Note over two: the machine runs here
    two->>one: it touched page 7
    one->>two: page 7, at once
    one->>two: all other pages, the likely ones first
    Note over one: the last page has gone: its memory is given back
```

A Postgres in a machine with 6 GiB of memory rewrites 3 GB of tables without a pause. A client in a second machine, on the first server all the time, has one order after another confirmed over one connection. The database moves over 1 Gbit/s. The rewritten tables are `UNLOGGED`, to keep memory busy and not the disk; the orders are in an ordinary table. This shows that one client loses no confirmed order in a move, not what a crash of the machine would do:

| | virtax 0.1.23 | with late pages |
|---|---|---|
| The move | slowed to half its speed, then called off after 204 s | done after 85 s, and all memory there 28 to 29 s later |
| Held still | | 0.14 s, and 0.15 s on the way back |
| Longest the client waited for an answer | 0.20 s | 0.44 s, and 0.46 s on the way back |
| The same before the move | 0.67 s | 0.31 s |
| Confirmed orders lost | 0 of 140,408 | 0 of 253,128, there and back |

The hardest case is a machine whose four programs rewrite 4 GiB as fast as they can. They also check every page they wrote. We moved it three times with each of three virtaxes, each time a new machine in the same direction:

| | virtax 0.1.23 | our build, late pages off | our build, late pages on |
|---|---|---|---|
| The move | called off, three of three | called off, three of three | done, three of three |
| `vx` answered after | 220 to 222 s | 221 s | 84 s |
| The last page there, after the machine ran on the new server | | | 37 to 38 s |
| Held still | | | 0.15 to 0.16 s |
| Longest a program could not write | 0.37 to 0.39 s | 0.34 to 0.37 s | 0.68 to 0.79 s |
| All programs together, in the slowest ten seconds | 77 to 80 MB/s | 79 to 81 MB/s | 38 to 74 MB/s |
| Wrong pages | 0 | 0 | 0 |

Three more sets with a build of the same morning ended the same way. These are three different times: `vx` answers when the machine runs on the new server, the machine stands still for the 0.15 s, and only the last page, some 37 s after it runs there, ends the need for the old server. The programs write about 580 MB/s when nothing moves. A move slows them in every case, and more so with late pages; they are back at full speed once all pages are there. virtax slows them for longer, and then has not moved them. [`moves/rates.py`](moves/rates.py) says how the slowest ten seconds are found.

**What it is for:** taking a server out of service. `vx node drain` moves every machine away first, and tries again until all have moved. With this machine on it, virtax 0.1.23 had not drained the server after 2 h 18 min. It had called off 37 moves and sent 882 GiB for them. With late pages we drained a server four times: it was drained after 93 to 96 s, and its last page had left 28 to 32 s after that. Three of the four times it was also told to start again 6 to 7 s after it was drained, while it still had pages the machine needed. It waited for the last one, and only then went down.

We broke things while the pages were still coming. Each time every page arrived, none was wrong, and the machine did not start again:

| | Longest a program could not write |
|---|---|
| The connections between the two workers cut for 10 s | 10.3 s |
| The new server's worker started again | 1.9 s |
| The old server's worker started again | 11.3 s |
| The old server drained, and told to start again while it still had pages, three times | 0.7 to 0.8 s |

**Where it gains little or nothing:** a machine that writes only a little faster than the network carries. On 28 December virtax moved a Postgres that rewrites 1.9 GB of tables with two jobs by itself, in 165 s. Ours took 58 s one way and 160 s the other. The Postgres above is near that edge too: with late pages left off by mistake, it once moved the ordinary way in 139 s, and on the way back was called off after 206 s. And over 2.5 Gbit/s even the four programs above are slow enough: all three virtaxes moved them the ordinary way in 44 to 45 s, held still for less than 0.05 s. Late pages were on in one of them, and never used.

Measured on 30 December unless it says otherwise, on two Google Cloud `n2-standard-4` in one zone. Only what the servers send each other is slowed to 1 Gbit/s, not the storage pool, and connections take turns on it, as they do on Ubuntu by default. **[What each run logged is in evidence/](evidence/README.md)**, with a program that judges it again on your computer.

**The price:** until the last page is there, the machine needs both servers, and losing either loses it. virtax calls a server drained before that, so a normal shutdown now waits for the last page; [a cut in its power does not](docs/moves.md#taking-a-server-out-of-service). How virtax itself could know: [a proposal](docs/drain-proposal.md).

Late pages are off unless a worker's configuration says `move_late = true`, and are then used only where copying gets nowhere: a round leaves nearly as much as the one before it, or virtax would call the move off. A machine whose *disk* is written faster than the network carries is still called off, and runs on where it was.

How it works, and what happens when something breaks: [docs/moves.md](docs/moves.md).

## One machine on two servers

```text
$ vx machine console mch_ff10bcda93d9ad1a76ff
straddle# nproc
2
straddle# straddle-work
straddle-work: one processor counts the primes in 6.12s
straddle-work: 2 processors count them in 3.63s, 1.68 times as fast
```

Each server runs one of the guest's CPUs and is home to half of its memory. When a CPU touches a page that is on the other server, the page comes over an encrypted connection. virtax's own `vx` starts such a machine, stops it and opens its console.

In three runs each, this was 1.62 to 1.75 times as fast as one CPU. An ordinary virtax machine with two CPUs on one server is 1.94 to 1.96 times as fast. So this is no way to get more speed today.

It is an experiment: programs whose CPUs share much memory run slowly, and the machine has two CPUs at most. What it does, how it was checked, and every limit we know: [docs/straddle.md](docs/straddle.md).

## Run it

From two empty servers to both of these: [docs/setup.md](docs/setup.md). It takes about an hour, most of it building.

With that cluster, a busy machine moves, and its server is taken out of service:

```bash
scripts/check-move 1gbit          # four programs rewrite 4 GiB, about four minutes
scripts/check-drain 1gbit         # and its server is drained
```

A Postgres with a client, first checked, then to watch. `JOBS` and `TABLES` in front count only when its machine is made; the machine is used again after:

```bash
scripts/check-postgres 1gbit
scripts/demo postgres
```

The three virtaxes one after the other. This ends every machine that runs, and takes 20 minutes a set:

```bash
scripts/compare 1gbit abort abort late 1
```

One machine on two servers, beside an ordinary one:

```bash
scripts/check-vx
scripts/compare-split
```

## What is new, and where

| | |
|---|---|
| `worker/kernel/zig/Late.zig` in the fork | the host module: a page that is still coming, and whoever waits for it |
| `worker/bin/src/work/late/` in the fork | the worker: when to move this way, what to ask for first, and going on after a restart |
| `worker/vmm/src/vm/straddle/` in the fork | the VMM as one side of a machine on two servers |
| `src/` here | how the two sides agree on who holds a page, and their connection |
| `moves/`, `scripts/` here | the checks above |
| `evidence/` here | what they read from the servers |

`git diff 5e2917f34` in the fork shows all of it.

Neither idea is new in itself. QEMU can finish a move this way, where it is called post-copy, and [GiantVM](https://github.com/GiantVM) has spread one guest over several servers. What is new is that virtax does both.

## Licence

Apache License 2.0 (`LICENSE`). The patch to the guest's kernel, `guest/*.patch`, is under GPL-2.0-only, as Linux is.
