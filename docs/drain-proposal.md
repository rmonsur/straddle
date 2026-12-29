# A drain that waits for memory

**This is a proposal to virtax, and is not built.** What we built instead, and its limits, is in [moves.md](moves.md#taking-a-server-out-of-service).

## The gap

A machine moved with late pages runs on its new server while the old one still holds pages of it that are nowhere else. virtax calls the old server drained as soon as no machine is placed on it. For some 40 seconds, over 1 Gbit/s, "drained" then does not mean that the server may be switched off.

Our fork closes this for an orderly shutdown only, by having the server wait. The cluster itself does not know, so neither does whoever reads `vx node get`.

## Where it fits

virtax has the right place for this since its fourteenth rules, which came after the release we built on. A draining worker is drained only once it has nothing left to let go, and [`held_back`](https://github.com/boxd-sh/virtax/blob/f5517ea2f/cluster/src/apply.rs#L1500-L1522) counts two things: the disks it holds, and the machines that moved from it and are still on their way. Memory that is still owed is a third.

`arriving` itself cannot carry it. It ends when the machine runs on its new worker, which is just when a late move begins to owe. It also means that the move may still be undone, and this one no longer can be.

## The change

1. **A record on the machine:** `owes { from, attempt }`. The change that agrees the switch sets it, in the same step that places the machine on its new worker. So there is no moment at which the cluster has the one and not the other. In our fork that moment exists: the old worker writes down what it owes just after the switch is agreed, and one that is killed between the two forgets it.
2. **`held_back` lists it**, as `memory`, so `vx node get` names the machines a drain waits for.
3. **One new change, `Released { machine, attempt }`,** sent by the new worker once its last page is laid. It clears the record and settles drains, as the changes that end the other two waits do. The worker sends it until it is answered. A second one, or one of an earlier attempt, changes nothing.
4. **A way out when the pages are lost.** If `from` is found dead while the record stands, the machine cannot go on: the cluster says so on the machine, clears the record, and the dead worker is drained as it is today.
5. **A new number of rules.** Workers of a build before it do not know the change, so late moves stay off until the whole cluster has been raised.

## What must hold

- A worker is never drained while a record names it, unless it is dead.
- A record ends in exactly one way: released, lost, or gone with its machine.
- A record names the attempt it is of, and only that attempt's release clears it.
- Raising the rules halfway through a late move neither loses the record nor makes one up.

## Tests it needs

Beside virtax's own [`drained_tests.rs`](https://github.com/boxd-sh/virtax/blob/f5517ea2f/cluster/src/apply/held_tests/drained_tests.rs):

| Case | The drain |
|---|---|
| The switch is agreed with late pages, and the machine runs | waits, and names the machine |
| The release comes | ends |
| The release comes twice, or from an earlier attempt | is not changed by it |
| Two machines owe, and one is released | waits for the other |
| The switch is refused, or undone | was never held |
| The machine is stopped or removed before its last page | ends |
| Either worker starts again before the release | waits, and ends once it comes |
| The old worker is found dead | ends, and the machine is said to be lost |

## How to see the gap

`scripts/check-drain 1gbit` prints when virtax called the server drained and when the last page had left it, both by that server's clock.
