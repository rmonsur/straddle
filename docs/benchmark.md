# A benchmark that was announced before it ran

The other runs in [evidence/](../evidence/README.md) were made by us, with our own programs, in an order we chose. This one takes away what we could take away: the main workload is not ours, the order is not ours, and a run that went badly cannot disappear. It follows a protocol that a reviewer of this project wrote on 31 December.

It is still our run, on our two servers. A result that does not rest on our word needs someone else's: [Run it yourself](#run-it-yourself).

## What was fixed before

This part is as it was announced, but for where the trial's runs are. The ledger names [the commit with the rules](https://github.com/rmonsur/straddle/blob/a5848681c3de80f3d28e2cd5a3166895c128fb98/docs/benchmark.md).

**The question.** Under a steady load, can a machine be moved where virtax calls the move off, with every confirmed transaction kept, and when is the old server really free?

**The workloads.** `pgbench`, as it comes with PostgreSQL 17, with its own `tpcb-like` transactions: scale 100, 16 connections, 4 threads, 480 s, ordinary tables, every commit written to disk. Postgres has 4 GB of shared buffers and 8 GB of log, and is otherwise as it comes. Beside it one client has ten single orders a second confirmed. And our four programs that rewrite 4 GiB and check every page.

**The arms.** virtax 0.1.23 (`stock`), our build with late pages off (`off`), the same build with them on (`on`), and a run on 0.1.23 in which nothing moves (`none`). The programs of `off` and `on` are the same files.

| Workload | Between the servers | Runs |
|---|---|---|
| pgbench | 1 Gbit/s | stock, off, on, none |
| four programs | 1 Gbit/s | stock, off, on, none |
| four programs | 2.5 Gbit/s | stock, off, on |

**The order**, the seed of pgbench, and the second in which each move begins (60 to 90 s after the load did) come from one round of [drand](https://drand.love), a public source of random numbers. The ledger names the round before it exists. `bench/plan.py` turns the number into `bench/plan.tsv`. Our four programs have no seed: they write the same pattern each time.

**The ledger** is the branch [`ledger`](https://github.com/rmonsur/straddle/tree/ledger). A line is pushed before a run is set up, and another when it has ended, however it did. Each line holds the digest of the one before.

**The words for an end**, told from the journals before the arm is looked at:

| | |
|---|---|
| `COMPLETE_LATE` | It moved, pages followed, the last came, the old server was told, and the programs are right |
| `COMPLETE_ORDINARY` | It moved the ordinary way, and the programs are right |
| `POLICY_ABORT` | virtax called the move off because its rounds cannot close. No move |
| `ABORTED_FOR_ANOTHER_REASON` | It called it off for another reason, such as the disk. No move |
| `NO_MOVE` | None was asked for |
| `LOSS_OR_CORRUPTION` | A wrong page, a missing order, a balance that does not add up, or a machine that started again |
| `INCOMPLETE` | Something does not show, or virtax had not decided after 300 s |
| `INVALID_SETUP` | The build, the network or the machines were not as asked |
| `NOT_RUN` | The time was over |

**What is looked up after.** That the history table has as many rows as pgbench saw transactions finish, and that every account, teller and branch has the balance its history adds up to. Those cannot show *which* transaction was lost, so each confirmed order is also looked up by its number.

**What counts as time.** pgbench's speed and waits from the second of the move until its end, the same span in each run. `vx`'s answer, the machine's pause, the last page and the release of the old server are four different things and told apart.

**Rules.** A run that began is never begun again under its name. If virtax as released moves pgbench by itself, that is the result.

**What we knew before the announcement.** We tried the tools on pgbench once with `on` and once with `stock`, on 31 December. Both moved the ordinary way, after 50 and 51 s, lost nothing, and late pages were not used. So we expect no gain from them on pgbench. We changed neither the workload nor the rules after that. Those two runs are in the evidence as well, under `trial/`.

## What came out of the draw

Round 6776634 gave the same order in all three blocks: the run without a move first where there is one, then `stock`, `off`, `on`. That is chance. The three arms fall in one order in all blocks once in 36 draws, and over 6000 other numbers `plan.py` gives each order equally often. We did not draw again. It means that a server that grew faster or slower over the two hours could look like a difference between the arms, and the order does not rule that out.

## What came out

One run each, on 31 December. The time is when `vx` answered.

| | virtax 0.1.23 | our build, late pages off | our build, late pages on |
|---|---|---|---|
| pgbench, 1 Gbit/s | moved, 50 s | moved, 50 s | moved, 51 s |
| Four programs, 1 Gbit/s | record lost; the extra run: called off, 221 s | called off, 221 s | **moved with late pages, 83 s** |
| Four programs, 2.5 Gbit/s | moved, 46 s | moved, 44 s | moved, 44 s |

- **pgbench gains nothing from late pages.** virtax moved it by itself in every build, held still for 55 to 58 ms, and late pages were never used. All transactions that pgbench saw finish were in the database, 2,243,174 in the four runs, with no balance wrong, and all 19,810 orders of the single client.
- **It is faster after the move**: 1206 to 1211 transactions a second from the moment of the move on, against 1108 where nothing moved. That is no merit of a move. Its client stays on server one, and probably took from the same processors before.
- **The slowest transaction** took 620 ms with virtax 0.1.23, 709 with late pages off, 716 with them on, and 273 where nothing moved.
- **The four programs over 1 Gbit/s move only with late pages**: held still for 157 ms, the last page 37.2 s after the machine ran there, no page wrong. A program could not write for 923 ms at most, against 324 and 347 ms in the moves that were called off, and 23 where nothing moved.
- **Over 2.5 Gbit/s** all three move the ordinary way.

**The run without a record.** `edfd904544e2` is virtax 0.1.23 with the four programs over 1 Gbit/s. virtax had called the move off after 221 s when the laptop that runs the check lost its network, and the last readings are missing. It is `INCOMPLETE`, and was not begun again. What had been read of it is in `lost/`. The series stopped there. We made the tools wait for the network, which changes nothing that is measured, and went on with the slots that were left. After the last we made one more run like the lost one, `again1edfd90`. It is outside the plan: it came last, and not where the draw had put it. The ledger says all this, each before the next run began.

**What a reader cannot check.** The digest that the ledger has of each run is of all its files as they were read. We publish of them what the verdict needs: not pgbench's own log, with a line for each transaction, but how many ended in each second.

All of it is in [evidence/2026-12-31-announced/](../evidence/2026-12-31-announced/), with the ledger.

## Run it yourself

With a cluster of your own ([setup.md](setup.md)), and a branch of your own for the ledger:

```bash
git worktree add --orphan -b my-ledger ../my-ledger
python3 bench/plan.py ROUND RANDOMNESS > bench/plan.tsv     # a round you named before
bench/run ../my-ledger/ledger.jsonl
```

It takes about two hours, and ends all machines named `database`, `client` and `mover`.
