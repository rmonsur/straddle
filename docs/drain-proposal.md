# A drain that waits for memory

**Built and run live, on a branch of its own:** [`drain-obligation`](https://github.com/rmonsur/virtax-straddle/tree/drain-obligation) of our fork. The runs below are of its commit [`92f823e80`](https://github.com/rmonsur/virtax-straddle/tree/92f823e8089b07160d7463775076b9e71d793dc8), which is `entry` and [this difference](https://github.com/rmonsur/virtax-straddle/compare/3c516ffc92127b8b3e4e69d778fc27ce27403015...92f823e8089b07160d7463775076b9e71d793dc8); the one after it changes a test only. It is not in the build that our benchmarks measured, which is the branch `entry`, and not in virtax. On it, virtax's own cluster calls a server drained only once no machine needs its memory any more.

## The gap

A machine moved with late pages runs on its new server while the old one still holds pages of it that are nowhere else. virtax calls the old server drained as soon as no machine is placed on it. For some 30 seconds, over 1 Gbit/s, "drained" then does not mean that the server may be switched off. On 28 December we believed it, and lost the machine.

The branch `entry` closes this for an orderly shutdown only, by having the server wait. The cluster itself does not know, so neither does whoever reads `vx node get`. And it has a short moment of its own: the old worker writes down what it owes just after the switch is agreed, so one that is killed between the two forgets it.

## What came of it

On 2 January we drained a server ten times over 1 Gbit/s, each time with the machine that rewrites 4 GiB on it. Ten of ten passed: the cluster named the machine while its pages still came, called the server drained after the last one, and no page was wrong. The guest stayed up throughout.

| What was broken | Runs | Drained, after the last page had come | Longest a program could not write |
|---|---|---|---|
| Nothing | 1 | 0.1 s | 0.8 s |
| The old worker killed, 0.1 to 0.3 s after it had switched the machine over | 3 | 0.1 to 0.4 s | 6.0 to 6.7 s |
| The old worker killed **after the cluster had the switch and before the worker noted it** | 3 | 0.1 to 1.0 s | 8.0 to 14.0 s |
| The old server **cut off 3 to 4 s after it was called drained**, without shutting down | 3 | 0.2 to 0.6 s | 0.7 to 0.9 s |

The cluster was asked about twice a second, so the third column is no finer than that.

- **The worst moment lasts a few milliseconds.** To hit it, [`moves/between.py`](../moves/between.py) stops the old worker and lets it go on for a millisecond at a time, until the cluster has the switch and the worker's note on disk does not. Then it kills it. The branch `entry` would lose the machine there, by how it is built; we have not run that.
- **A killed worker costs the machine seconds.** It waits for a page until the worker is back, and virtax's own service waits longer before each start after a crash: 2 s at first, up to a minute.
- **Cut off means cut off:** the kernel was told to start again at once, with nothing shut down. What the worker had logged was written out first, for us to read. It was not the power of a real server.
- **An eleventh run is not counted.** It had the worker killed as in the third row, but we had forgotten to give the second server its way to the first worker back after it was cut off. The machine waited for 524 s, until we did, and then went on with no page wrong. The drain waited too, longer than our check did, so its verdict is `INCOMPLETE`. It is in `spoiled/`.

## Which build it was

Each of the eleven records names what its workers were built from: `virtax-straddle-drain@92f823e80,straddle@e36dac324+`.

- **The fork was as committed.** You can check out `92f823e80` and read what ran.
- **This repository was not, which is what the `+` says:** files that git follows had changes when they were copied to the servers. They were the scripts and checks of these very trials, committed after them. Nothing in `src/`, `Cargo.lock` or `scripts/build` differs between `e36dac324` and that commit.
- **The records do not prove the last point.** They keep the fingerprints of the worker, the VMM and the host module that ran, and not the changes. So nobody can show from them alone that a clean checkout builds the same.

**Two safety faults of our own test, fixed after the trials.** `check-owed cut` would have cut the server off also if the cluster had not called it drained within ten minutes, when it may hold the only copy of some pages. And `between.py` would have killed the worker also if it had missed the moment, or could have left it stopped. No trial met either: in all three cuts the cluster had said drained first, and all four kills hit the moment. [The tests](../moves/test_between.py) now hold both. The fixed scripts have not been run against the live servers. One gap is left: if `between.py` is itself killed with `kill -9`, it cannot let the worker go on, and its first lines say how to.

## How it works

1. **A record on the machine:** `owed { from, to, attempt }`. The change that agrees the switch sets it, in the same step that places the machine on its new worker. So there is no moment at which the cluster has the one and not the other.
2. **A worker is drained only when no machine is on it and none owes from it.** `vx node get` names the machines it waits for, as "Memory needed by".
3. **One new change, `Released { machine, by, attempt }`,** which the new worker sends once its last page is laid, and again until it is taken. It clears the record and settles the drains. One said twice changes nothing. One of another attempt, or from a worker that the machine is not on, is refused.
4. **The old worker notes that it prepared a switch, on disk, before it holds the machine still.** If it dies, the next one asks the cluster what became of that switch, and owes the pages or forgets them.
5. **A new number of rules, 13.** A worker uses late pages on this branch only once every node of the cluster follows them.

A record ends when its pages are released, or when the machine stops, is removed, or is brought back. Nothing else ends it: **a worker that is silent or found dead releases nothing**, and neither do pages that are lost. The drain then waits until a person decides.

The cluster's part is [`cluster/src/apply/owed.rs`](https://github.com/rmonsur/virtax-straddle/blob/drain-obligation/cluster/src/apply/owed.rs), the worker's is [`worker/bin/src/work/late/obligation.rs`](https://github.com/rmonsur/virtax-straddle/blob/drain-obligation/worker/bin/src/work/late/obligation.rs).

## How it was tested

- [Twelve tests](https://github.com/rmonsur/virtax-straddle/blob/drain-obligation/cluster/src/apply/owed_tests.rs) of the cluster's rules, and others of the worker's side of them. [GitHub runs them](https://github.com/rmonsur/virtax-straddle/actions/runs/53178640161) with virtax's own suites for the worker, the cluster and the VMM.
- virtax's tests that replay the logs of older clusters leave the same state as before.
- The live drains above. They are in [evidence/2027-01-02-owed](../evidence/README.md), and `python3 moves/evidence.py check` judges them again.

## What it does not do

- **Losing either server before the last page still loses the machine.** The cluster now says for how long that is so. It does not make it shorter.
- **There is no way back.** A cluster that follows rules 13 cannot return to a released virtax, other than by being wiped.
- **These are not virtax's own rules 13.** Later releases of virtax have rules of that number that mean something else. This branch cannot be upgraded to them, and would have to be fitted into them: they have a place for it, where [a drain already waits](https://github.com/boxd-sh/virtax/blob/f5517ea2f/cluster/src/apply.rs#L1500-L1522) for disks and for machines on their way.
- **A node is trusted to say who it is.** All nodes of a cluster share one key, so the leader checks which worker a release names, and not which one sent it.
- It ran on two servers, with one machine at a time. The change of the control node's leader is tested, and was not run live: there was one control node.

## Try it

It needs the two servers of [setup.md](setup.md), and the branch checked out beside this repository as `virtax-straddle-drain`. The cluster has to be wiped to go back.

```sh
export STRADDLE_FORK=virtax-straddle-drain
scripts/sync && scripts/dev run "STRADDLE_FORK=$STRADDLE_FORK bash straddle/scripts/build"
scripts/cluster tracked        # our control node, vx and workers; rules 13 hold half a minute later
scripts/check-owed 1gbit           # one drain
scripts/check-owed 1gbit between   # the old worker killed at the worst moment
scripts/check-owed 1gbit cut       # the old server cut off once it is drained
scripts/cluster back               # what that server needs after
```
