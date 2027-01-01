# A benchmark that was announced before it ran

The other runs in [evidence/](../evidence/README.md) were made by us, with our own programs, in an order we chose. This one takes away what we could take away: the main workload is not ours, and neither is the order. The published plan and GitHub's history let a reader check that no slot was left out. It follows a protocol that a reviewer of this project wrote on 31 December.

It is a comparison that we announced in public and ran ourselves, on our two servers. A result that does not rest on our word needs someone else's: [Run it yourself](#run-it-yourself).

It has one run of each kind, and its moves began late. [A second one](benchmark-2.md) has three, on time.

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

Round 6776634 gave the same order in all three blocks: the run without a move first where there is one, then `stock`, `off`, `on`. That is chance. The three arms fall in one order in all blocks once in 36 draws, and over 6000 other numbers `plan.py` gives each order about equally often. We did not draw again. It means that a server that grew faster or slower over the two hours could look like a difference between the arms, and the order does not rule that out.

## Where we did not keep to the rules

Written on 1 January 2027 in Dhaka, after a review found the first of these. The rules above are as they were.

**The moves began later than the draw said.** The rules give the second of the load in which each move begins. The runner used it as the least time to wait. Reading the state of both servers took longer than that, and the runner did not say so. What the programs had said before the move was asked for shows for how long the load had run at least:

| Runs | Drawn | The load had run, at least |
|---|---|---|
| pgbench, 1 Gbit/s: stock, off, on | 63 s | 71 s, 73 s, 78 s |
| Four programs, 1 Gbit/s: stock (record lost), off, on | 63 s | 89 s each |
| The extra run with stock | 63 s | 97 s |
| Four programs, 2.5 Gbit/s: stock, off, on | 87 s | 91 s, 90 s, 89 s |

The moment itself was not written down. We kept every result. They show which moves ended under a steady load. They cannot show what a move that begins at 63 s does to speed, and what is said of pgbench's speed below is counted from the scheduled second, not from the move. The runner now writes down when it asked, and calls a run whose move is more than a second off not comparable in time.

**One end was pushed late.** The laptop had no network when `edfd904544e2` ended, at 16:44:37 UTC. That line reached GitHub at 16:49:36, with the note on what had happened, and before the next run began.

## What came out

One run each, on 31 December. The time is when `vx` answered.

| | virtax 0.1.23 | our build, late pages off | our build, late pages on |
|---|---|---|---|
| pgbench, 1 Gbit/s | moved, 50 s | moved, 50 s | moved, 51 s |
| Four programs, 1 Gbit/s | **`INCOMPLETE`** | called off, 221 s | **moved with late pages, 83 s** |
| &nbsp;&nbsp;an extra run, outside the draw | called off, 221 s | | |
| Four programs, 2.5 Gbit/s | moved, 46 s | moved, 44 s | moved, 44 s |

**The four programs over 1 Gbit/s** ended their move only with late pages. Four different things were measured, and they do not add up to one another:

| | |
|---|---|
| `vx` answered, from when it was asked | 83 s |
| The machine stood still | 157 ms |
| The last page came, after the machine ran on the new server, by that server's clock | 37.2 s |
| The old server gave the memory back, after it held the machine still, by its own clock | 37.2 s |
| A program could not write, at most | 923 ms |

No page was wrong. The programs waited 324 and 347 ms at most in the moves that were called off, and 23 ms where nothing moved.

**Over 2.5 Gbit/s** all three move the ordinary way.

**pgbench** moved the ordinary way in all three, and late pages were never used. So this says nothing of what late pages do to a database. Over the four runs, one of them without a move, pgbench saw 2,243,174 transactions finish, and the history tables had as many rows. No balance was wrong. Another client had 19,810 numbered orders confirmed, and every one was in its database. The counts cannot say *which* transaction of pgbench is there; the numbers of the orders can.

| pgbench, from the scheduled 63 s to 480 s | nothing moves | stock | off | on |
|---|---|---|---|---|
| Transactions a second | 1108 | 1206 | 1209 | 1211 |
| 99 % took at most | 32.7 ms | 29.9 ms | 30.2 ms | 29.8 ms |
| Longest transaction that ended in that time | 273 ms | 620 ms | 709 ms | 716 ms |
| Longest of the whole run | 432 ms | 688 ms | 2218 ms | 716 ms |
| &nbsp;&nbsp;and when it ended, after the first began | 30.8 s | 25.2 s | 4.9 s | 145.5 s |

These describe four runs. With one of each kind they show neither that a move makes pgbench faster nor that our build costs nothing. The runs that moved had the database on another server than its client afterwards, which alone may change how fast both are. The longest wait with late pages off came 4.9 s into the load, long before any move.

**The run without a record.** `edfd904544e2` is virtax 0.1.23 with the four programs over 1 Gbit/s. The old server's log shows that virtax called the move off, as its rounds could not close. Then the laptop that runs the check lost its network, and the last readings are missing, among them how long `vx` took. It is `INCOMPLETE`, and was not begun again. What had been read of it is in `lost/`. The series stopped there. We made the tools wait for the network, which changes nothing that is measured, and went on with the slots that were left. After the last we made one more run like the lost one, `again1edfd90`. It is outside the plan: it came last, and not where the draw had put it. The ledger says all this, each before the next run began.

**What a reader cannot check.** That we made no run in private: no ledger can show that. And the digest that the ledger has of each run is of all its files as they were read, of which we publish what the verdict needs. `pgbench-log/FILES.tsv` names each of those files by its own digest. The ledger has had the digest of that list since 19:08 UTC, an hour and a half after the last run, and not from before.

## Try to prove it wrong

| | |
|---|---|
| A line of the table, from its slot to its files | [the table on the site](https://rmonsur.github.io/straddle/docs/benchmark/) links each run to its line in the ledger and to its files |
| The verdict on every run | `python3 moves/evidence.py check` |
| That the plan, the ledger and the files fit together | `python3 bench/rehearse.py` |
| pgbench's numbers, from its own log of 2,243,174 lines | `python3 moves/pgbench_log.py check` |
| That no file changed | `shasum -c EVIDENCE.sha256` |

pgbench's log has a line for each transaction. The summary counts from when its client began. We read that time during the run and did not save it. For each run, `START.tsv` contains a fitted offset that reproduces the rounded summary. This checks that the numbers are consistent. The exact original client start and migration request times remain unknown.

All of it is in [evidence/2026-12-31-announced/](../evidence/2026-12-31-announced/), with the ledger.

## Run it yourself

First without a server. This writes a ledger of its own into a directory that it deletes after, with the round and the ends of 31 December:

```bash
python3 bench/rehearse.py
```

Then with a cluster of your own, as [setup.md](setup.md) makes it. `bench/run` ends all machines named `database`, `client` and `mover` on it, and does not begin beside any other. It takes about two hours, for which the two servers of the guide cost about $1. They stop by themselves after four.

1. **Someone else watches.** Whoever they are, they should have the plan and each line of the ledger as it comes, in a place that you cannot write to. Without them, it is one more run on the runner's word.
2. **A ledger of your own**, on a branch that you push:

   ```bash
   git worktree add --orphan -b my-ledger ../my-ledger
   ledger=../my-ledger/ledger.jsonl
   ```

3. **Say beforehand** which commit has the rules, and which round of drand will give the order. Take one that is minutes away: round N comes at 1595431050 + 30 (N − 1) seconds of Unix time.

   ```bash
   round=$(( ($(date +%s) + 600 - 1595431050) / 30 + 1 ))
   python3 bench/ledger.py $ledger ANNOUNCE rules=$(git rev-parse HEAD) beacon=https://api.drand.sh/public/$round round=$round runs=11
   ```

4. **Once the round has come**, draw the plan, and write down its digest:

   ```bash
   number=$(curl -fsS https://api.drand.sh/public/$round | jq -r .randomness)
   python3 bench/plan.py $round $number > bench/plan.tsv
   python3 bench/ledger.py $ledger PLAN round=$round randomness=$number plan_sha256=$(shasum -a 256 bench/plan.tsv | cut -d' ' -f1)
   ```

5. **Run it.** After the time given, in UTC, no slot is begun, and the rest is written down as not run:

   ```bash
   bench/run $ledger 18:30
   ```

6. **If it breaks off**, call `bench/run` again. A slot that has a line is not begun again. One that has a start and no end needs its end by hand, `python3 bench/ledger.py $ledger END slot=SLOT outcome=INCOMPLETE why=WHAT_HAPPENED`. Any run outside the plan needs a `NOTE about=NAME said=WHY` before its start.
7. **Look**: `python3 bench/ledger.py $ledger check`, then `python3 moves/report.py logs/NAME` for each run.
8. **Stop the servers**: `scripts/dev down`, and `STRADDLE_SERVER=dev2 scripts/dev down`.

With this runner a move drawn for 60 to 90 s will often be asked for too late, and be called not comparable in time. Whoever repeats this should first get everything ready before the load begins, make at least three blocks for each workload with the arms in changing order, and put the client on a server of its own.
