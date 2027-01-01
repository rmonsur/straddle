# Evidence

What our checks read from the servers, for anyone to judge again. It needs Python 3.9 and nothing else: no server, no network.

```bash
python3 moves/evidence.py check                # the verdict on each run since 30 December
python3 evidence/2026-12-28/replay.py          # the runs of 28 December; --step waits for Enter after each
```

## 2 January, drains that the cluster itself keeps open

`2027-01-02-owed/`, with another build than all others here: the branch [`drain-obligation`](../docs/drain-proposal.md) of our fork, with its own control node. `python3 moves/owed.py --again evidence/2027-01-02-owed/NAME` reads one of them again.

| Names that end in | What | Verdicts |
|---|---|---|
| `1gbit` | One drain with nothing broken | `PASS` |
| `kill-0`, `-50`, `-100` | The old worker killed. The number is how many ms after the machine was held still we had asked for. It came later, 0.1 to 0.3 s after the switch was over | `PASS` |
| `between` | The old worker killed after the cluster had the switch and before the worker noted it, three times | `PASS` |
| `cut` | The old server started anew without shutting down, 3 to 4 s after it was called drained, three times | `PASS` |
| `spoiled/` | A fourth `between`. We had not given the second server its way to the first worker back, and the machine waited for it for 524 s | `INCOMPLETE` |

`NAME.looks` is what the cluster said of the drained server, about twice a second: when asked, when answered, its membership, and the machines that still need memory of it.

## 1 January, the second announced benchmark

`2027-01-01-second/`, by [rules that were public first](../docs/benchmark-2.md), which also say what came out. `python3 moves/second.py` makes its tables.

| Directory | What | Verdicts |
|---|---|---|
| the directory itself | The 44 runs of the plan, begun in the night to 1 January. `ledger.jsonl` and `plan.tsv` are as they were pushed | `EXPECTED_ABORT` for the four programs and stress-ng without late pages, from 120 MB/s on in the sweep, `PASS` for all others |
| `trial/` | Five runs from before the announcement, to try the tools, with their ledger and plan | `EXPECTED_ABORT` for stress-ng with late pages off, `PASS` for the others |

A record's `timing` says when the load was let go, when the move was asked for and when `vx` answered, all by the first server's clock. In the runs without a move `asked` is the second in which one would have been.

## 31 December, the announced benchmark

`2026-12-31-announced/`, by [rules that were public first](../docs/benchmark.md), which also say what came out:

| Directory | What | Verdicts |
|---|---|---|
| the directory itself | The runs of the plan, and one more, `again1edfd90`, for the one whose record was lost. `ledger.jsonl` and `plan.tsv` are as they were pushed. The last two lines of the ledger are from after the runs, and correct what we had said of when the moves began | `EXPECTED_ABORT` for the four programs over 1 Gbit/s with stock and off, `PASS` for all others |
| `lost/` | What had been read of `edfd904544e2` when the laptop lost its network. Of the new server nothing of the machine shows, as in every move that is called off. There is no verdict on it | |
| `trial/` | Two runs of pgbench from before the announcement, to try the tools, with the ledger of the trial | `PASS` |
| `pgbench-log/` | pgbench's own log of its four runs, a line for each transaction: `python3 moves/pgbench_log.py check` adds it up again. `FILES.tsv` names every file that was read of the runs, also those we do not publish, by its digest | |
| `faults/` | Late pages with the network cut, and either worker started again, once more | `PASS` |

`NAME.seconds` is how many transactions of pgbench ended in each second, `.spans` what that comes to before and since the second that the draw gave, which is not when the move was asked for, `.out` what pgbench said at its end, `.sums` what the database holds.

## 30 December, the second series

`2026-12-30-second/` is what the README's numbers are from, but for those of the announced benchmark. We had made the checks stricter, and then ran everything again with them:

| Directory | What | Verdicts |
|---|---|---|
| `compared/` | The four programs that rewrite 4 GiB, moved from server one to two over 1 Gbit/s with virtax 0.1.23 (`stock`), our build with late pages off (`off`) and with them on (`on`): three sets, in changing order | `EXPECTED_ABORT` for stock and off, `PASS` for on |
| `faster/` | The same once over 2.5 Gbit/s. All three moved the ordinary way | `PASS` |
| `faults/` | With late pages: nothing broken, either worker started again, and the network cut, twice | `PASS` |
| `drain/` | Its server drained once, and three times drained and told to start again 6 to 7 s later, while it still had pages. The last of these is the one in the video | `PASS` |
| `postgres/` | A Postgres with a client: there and back with ours, and called off by virtax 0.1.23 | `PASS`, `PASS`, `EXPECTED_ABORT` |
| `split/` | One program in a machine on two servers and in an ordinary one, three times each. What `scripts/check-vx` said. And what `scripts/watch-split` showed of two such machines that ran at once | |
| `spoiled/` | Seven runs that we do not count, see below | |

**`spoiled/`** holds mistakes of ours in how the runs were set up, and no number in the README's tables is from there:

- Two moves of the Postgres ran with late pages off, because the build before it in the series was still in place. It moved the ordinary way in 139 s, and on the way back was called off after 206 s, with no order lost. Their verdict is `FAIL`, since late pages were what we had told the check to expect. So virtax can sometimes move this Postgres by itself.
- Four drains and one move over 2.5 Gbit/s ran while a database left over from before took from the same processors. A record now names the other machines that ran, and `scripts/compare` does not start beside any.

All seven were made again. An eighth, the second move of that 2.5 Gbit/s set, we stopped when we noticed the database; it has no record to judge. No other run of this series is left out.

## 30 December, the first series

`2026-12-30/`, with builds from earlier that day:

| Directory | What | Verdicts |
|---|---|---|
| `compared/` | The four programs that rewrite 4 GiB, moved from server one to two with virtax 0.1.23 (`stock`), our build with late pages off (`off`) and with them on (`on`): three sets, in changing order | `EXPECTED_ABORT` for stock and off, `PASS` for on |
| `faster/` | The same once over 2.5 Gbit/s | `PASS`, `PASS`, `FAIL`: see below |
| `faults/` | The same machine moved four times: nothing broken, either worker started again, the network cut | `PASS` |
| `drain/` | Its server drained once, and drained and started again at once three times | `PASS` |
| `postgres/` | A Postgres with a client: called off by virtax 0.1.23, and there and back with ours | `EXPECTED_ABORT`, `PASS`, `PASS` |
| `split/` | One program in a machine on two servers and in an ordinary one, three times each: what it printed. And once what `scripts/watch-split` showed | |
| `from-empty/` | The two checks that end [docs/setup.md](../docs/setup.md), after its steps from an empty cluster on: what `scripts/check-vx` said, and one move | `PASS` |
| `before-the-fix/` | Three moves with an earlier build of the same day | `PASS`, `PASS`, `FAIL` |

**The run that failed in `faster/`** is a wrong guess of ours, not a fault. We had told the check that late pages would be used. Over 2.5 Gbit/s they were not needed, and the machine moved the ordinary way, as it did with the other two.

**The run that failed in `before-the-fix/`** did so twice over. One of our scripts was edited while it ran, so `vx` did not end well: that is what the verdict names. But its times also showed a real fault. After the new server's worker had started again, programs waited up to 36 s for a page, where 2 s is usual, because the pages they waited for were no longer asked for first. [Commit 7c8878683](https://github.com/rmonsur/virtax-straddle/commit/7c8878683) mends that, and all other runs are with it.

Set 2 of `compared/` was broken off when the laptop that ran the check lost its power, and was made again from the start; the one move of it that had ended is in there as well. We also stopped one move with the earlier build ourselves, once its fault was found. No other run of the day is left out.

## The tests of the changed virtax

[GitHub ran them](https://github.com/rmonsur/virtax-straddle/actions/runs/52674522995) at commit [`e1c1630c7`](https://github.com/rmonsur/virtax-straddle/commit/e1c1630c78c28d756c79d89b5470851617be5dd6) of the fork, by [a workflow of ours](https://github.com/rmonsur/virtax-straddle/blob/entry/.github/workflows/late-moves.yml). `virtax-tests/` keeps the line of each test, for when GitHub has deleted its logs. The ignored ones are virtax's own, which it ignores as well:

| In the fork | Passed | Failed | Ignored |
|---|---|---|---|
| `cargo test --locked -p virtax-worker --bins` | 1095 | 0 | 16 |
| `cargo test --locked -p virtax-vmm --lib` | 242 | 0 | 61 |
| `cargo test --locked -p virtax-cluster --lib` | 1167 | 0 | 12 |
| `worker/kernel/try/in-vm`: the host module, in a virtual machine | 119 | 0 | 0 |
| `cargo clippy --locked --all-targets -- -D warnings` for these three | clean | | |

## What a run holds

- `NAME.json`: what was asked for, which programs ran on both servers (the first digits of their SHA-256, and the host module's `srcversion`), how the network was slowed, and what broke
- `NAME.source`, `NAME.target`: what the workers on the old and the new server logged of this machine since the move began, only the lines that the verdict reads
- `NAME.hook`: what a server that was to start again logged while it waited for the last page
- `NAME.before`, `.settled`, `.after`: what the programs in the machine, or the database's client, said until then; `.kept` is every order in the database at the end
- `INDEX.tsv`: each run's verdict and digest. `TEXTS.tsv`: digests of what is no move, such as what a machine on two servers printed

The verdict wants every step named by the right server, of this move, and in its order by one server's clock. `moves/test_tampered.py` takes these very runs, leaves out or changes one thing at a time, and wants none of them to be a success after that. A slowest ten seconds of the programs is found by `moves/rates.py`: it weighs the rate that each writer reported for each interval with how much of the ten seconds the interval covers, sums over the writers, and advances by a second at a time.

`python3 moves/report.py` also says whether a run's *times* may be compared: not if other machines ran beside it, nor if the record does not say. The nine moves in `compared/` and the five in `faults/` are from before a record said so. That no other machine ran beside them is our word, and not in the data.

The lines in which a server says that it waits had its internal name in them at first. We took that out on 31 December, and changed nothing else in them.

`EVIDENCE.sha256`, beside this directory, names every file here: `shasum -c EVIDENCE.sha256`. The digests show that a file changed since it was packed. They do not prove how a run was made; for that, make it yourself: [docs/setup.md](../docs/setup.md).

## 28 December

[2026-12-28/](2026-12-28/README.md) holds the runs of an earlier build, with an analysis of its own. It keeps two moves as `INCOMPLETE`: their logs do not show the last page, since our check of that day stopped reading too early. `faults/` above has the same two again, complete. The drain with virtax 0.1.23 for 2 h 18 min is from here.
