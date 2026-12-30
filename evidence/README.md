# Evidence

What our checks read from the servers, for anyone to judge again. It needs Python 3.9 and nothing else: no server, no network.

```bash
python3 moves/evidence.py check                # the verdict on each run of 30 December, from its own lines
python3 evidence/2026-12-28/replay.py          # the runs of 28 December; --step waits for Enter after each
```

## 30 December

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

The digests show that a file changed since it was packed. They do not prove how a run was made; for that, make it yourself: [docs/setup.md](../docs/setup.md).

## 28 December

[2026-12-28/](2026-12-28/README.md) holds the runs of an earlier build, with an analysis of its own. It keeps two moves as `INCOMPLETE`: their logs do not show the last page, since our check of that day stopped reading too early. `faults/` above has the same two again, complete. The drain with virtax 0.1.23 for 2 h 18 min is from here.
