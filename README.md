# straddle

Two things [virtax](https://virtax.dev) could not do with a running machine and two servers:

1. **Move a machine that is too busy to move.** virtax calls the move off when its programs write memory faster than the network carries. Ours finishes, and the programs in the machine keep running.
2. **Run one machine on both servers at once.** One Linux guest, with a CPU and half of its memory on each.

Everything here was built during the virtax holiday hackathon, on top of virtax 0.1.23. The changed virtax is in [virtax-straddle](https://github.com/rmonsur/virtax-straddle).

## Moves that finish

virtax copies a machine's memory while it runs, and calls the move off when the machine writes faster than the network carries. [Its documentation](https://docs.virtax.dev/internals/machines-and-points#move) says so. We let the machine run on the other server before all of its memory is there. The pages it touches come first, the rest right after.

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

A machine with 6 GiB of memory, whose programs rewrite 4 GiB as fast as they can and check every page, moves over 1 Gbit/s:

| | virtax 0.1.23 | with late pages |
|---|---|---|
| The move | called off after 234 s | done after 85 s, and all memory there 37 s later |
| Longest a program could not write | 0.3 s | 0.6 s |
| While that lasts, the programs run at | a tenth of their speed for the last 70 s, and the machine has not moved | a tenth of their speed on average for the last 37 s |
| Wrong pages | 0 of 200 GiB checked | 0 of 366 GiB checked, over four moves |

A busy Postgres moves the same way. It rewrites 1.9 GB of tables without a pause, while a client on the first server has one order after another confirmed over one connection:

| | virtax 0.1.23 | with late pages |
|---|---|---|
| The move | done after 135 s, slowed to a half and then a quarter of its speed at the end | done after 85 s, and 57 s on the way back, never slowed |
| Longest the client waited for an answer | 0.26 s | 0.39 s and 0.29 s; 0.38 s with nothing moving |
| Orders confirmed / lost | 247,616 / 0 | 485,234 / 0 |

A heavier one, whose tables outgrow its memory, is called off by virtax after 234 s and was moved by ours in 87 s. Its client waited up to 4.5 s for an answer, and up to 4.4 s before the move began. Moving it back was called off: its disk was then written faster than the pool took it.

Then we broke things while the pages were still coming. The machine ran on each time, and no page was wrong:

| | Longest a program could not write |
|---|---|
| The network between the servers cut for 10 s | 10.2 s |
| The new server's worker started again | 2.1 s |
| The old server's worker started again | 11.3 s |

Measured on 28 December, on two Google Cloud `n2-standard-4` in one zone, by `scripts/check-move` and `scripts/check-postgres`. Only what the servers send each other is slowed to 1 Gbit/s, not the storage pool. Over 2.5 Gbit/s stock virtax moves this same machine by itself, in 62 s and held still for 39 ms. There is nothing to gain there, and our version leaves such moves as they are.

**The price:** until the last page is there, the machine needs both servers, and losing either loses it. So this is off unless a worker's configuration says `move_late = true`, and is then used only where copying gets nowhere: a round leaves nearly as much as the one before it, or virtax would call the move off. A machine whose *disk* is written faster than the network carries is still called off, and runs on where it was.

How it works, and what happens when something breaks: [docs/moves.md](docs/moves.md).

## One machine on two servers

```text
$ vx machine console mch_ff10bcda93d9ad1a76ff
straddle# nproc
2
straddle# straddle-work
straddle-work: one processor counts the primes in 5.61s
straddle-work: 2 processors count them in 3.46s, 1.62 times as fast
```

Each server runs one of the guest's CPUs and is home to half of its memory. When a CPU touches a page that is on the other server, the page comes over an encrypted connection. virtax's own `vx` starts such a machine, stops it and opens its console.

It is an experiment: programs whose CPUs share much memory run slowly, and the machine has two CPUs at most. What it does, how it was checked, and every limit we know: [docs/straddle.md](docs/straddle.md).

## Run it

From two empty servers to both of these: [docs/setup.md](docs/setup.md). It takes about an hour, most of it building.

```bash
scripts/cluster stock && scripts/check-move 1gbit    # virtax as released: called off
scripts/cluster ours  && scripts/check-move 1gbit    # finishes
scripts/check-postgres 1gbit                         # a busy Postgres, with a client connected
scripts/check-move 1gbit cut                         # and with the network cut on the way
scripts/check-vx                                     # one machine on two servers
```

## What is new, and where

| | |
|---|---|
| `worker/kernel/zig/Late.zig` in the fork | the host module: a page that is still coming, and whoever waits for it |
| `worker/bin/src/work/late/` in the fork | the worker: when to move this way, what to ask for first, and going on after a restart |
| `worker/vmm/src/vm/straddle/` in the fork | the VMM as one side of a machine on two servers |
| `src/` here | how the two sides agree on who holds a page, and their connection |
| `moves/`, `scripts/` here | the checks above |

`git diff 5e2917f34` in the fork shows all of it.

Neither idea is new in itself. QEMU can finish a move this way, where it is called post-copy, and [GiantVM](https://github.com/GiantVM) has spread one guest over several servers. What is new is that virtax does both.

## Licence

Apache License 2.0 (`LICENSE`). The patch to the guest's kernel, `guest/*.patch`, is under GPL-2.0-only, as Linux is.
