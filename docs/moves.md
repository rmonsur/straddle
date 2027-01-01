# Moves that finish

virtax moves a running machine by copying its memory while it runs, round after round, and then holds it still for the last bit. A machine that writes faster than the network carries never gets to a last bit. virtax then calls the move off, and the machine stays where it was.

With `move_late = true` in a worker's `[own]` table, such a machine is moved all the same. It is held still, its processors' state is sent, and it runs on the other server at once. The memory that is still missing follows, the pages it waits for first.

This way of moving is known as post-copy, and QEMU has it. What is new here is that virtax can do it, and that it is built into virtax's own kernel module, which is what every machine's memory comes from.

## When it is used

Only where virtax would have called the move off, or where the rounds are getting nowhere: one left at least nine tenths of what the one before it left, and that takes over a second to carry. Every other move goes as before.

A machine that writes to its **disk** faster than the network carries is still called off, and runs on where it was. The new server must first have caught up with the disk, and that is virtax's own rule, which we did not change. We saw it on 28 December with a Postgres that wrote to its disk all the time, over 1 Gbit/s: the move was called off after 194 s, and no confirmed order was lost.

## What happens to a page

1. The worker the machine leaves names every page that was written since it was last sent.
2. The other worker tells its host module that these pages are **late**, before the machine runs there. What an earlier round left in them may not be seen by anyone.
3. The machine runs. When it touches a late page, the module puts the processor that did to sleep, and tells the worker which page is waited for. The machine's disks and network cards wait in the same way.
4. The worker asks for that page and the 64 KiB around it. When it comes, the module lays it, and the processor goes on.
5. Meanwhile four calls fetch everything else. They go on from where the machine waited last, so a program that goes through its memory soon finds the pages there already.

The module lays a page only if it is still late, so a page that comes twice never overwrites what the machine wrote since. After marking, the worker compares how many pages the module waits for with how many it named, and refuses the machine if any are missing.

## When something breaks

- **The network is cut:** the machine waits when it touches a missing page, and goes on when the network is back.
- **Either worker is started again:** the machine runs on. Both workers keep a note of the unfinished move, and go on with it.
- **Either server is lost before the last page came:** the machine is lost, since its memory is on both. This is the price of moving this way, and why it is used only where a move would otherwise not happen. A capture, a hibernation and another move of the machine wait until all of its memory is there.
- **The pages are lost for good:** the machine cannot go on, but it can be stopped as any other, and started again from its disk. An old server that was started again answers that it no longer has the pages.
- **The old worker dies in one short moment:** it writes down that it owes pages just after the cluster has agreed the switch. A worker killed between the two forgets it, and the machine is lost. We have not seen it, but nothing rules it out. [A separate branch](drain-proposal.md) closes it.

## Taking a server out of service

This is where such a machine hurts most. `vx node drain` moves every machine off a server, so that it can be switched off, and virtax tries again for as long as a machine does not move. One that is too busy to move holds the whole server up.

With the four programs that rewrite 4 GiB, over 1 Gbit/s:

| | virtax 0.1.23 | with late pages |
|---|---|---|
| Drained | not after 2 h 18 min, when we stopped it: 37 moves of about 220 s each, all called off | after 93 s to 96 s, four of four times |
| Every page on the other server | | 28 s to 32 s after that |

**virtax says "drained" too early here.** It does so as soon as no machine runs on the server, and does not know that one may still need pages from it. On 28 December we started the server again at that moment, and the machine was lost.

So a server that is shut down or started again in the normal way now waits until the last page has gone, 15 minutes at most: `installer/node/systemd/virtax-worker.service.d/late.conf` in the fork. On 30 December we told a server to start again 6 to 7 s after it was drained, while it still had pages the machine needed, three times. Each time it said that it waits, went down 2 s to 3 s after the last page had left, and came back. The machine ran on, and no page was wrong. Two limits remain:

- It does not help when the power is cut, or the server is switched off by force. Wait for `every page of the moved machine is here` in the log of the other server's worker first.
- `scripts/cluster ours` puts the file in place. virtax's own installer does not.

The proper place for this is virtax's control node, which would call the server drained only once the last page has gone. That changes the rules that all nodes of a cluster agree on, and a cluster with new rules cannot go back to a released virtax. We built that [on a branch of its own](drain-proposal.md), which is not the build measured here.

## Try it

`scripts/check-move 1gbit` slows the network between the two servers to 1 Gbit/s and moves a machine that rewrites 4 GiB as fast as it can. The programs in it check every page they wrote. Add `cut`, `restart-target` or `restart-source` to break something on the way.

`scripts/check-drain 1gbit` then takes the server that this machine runs on out of service, and puts it back. With `reboot` it starts the server again as soon as virtax calls it drained. The machine must be on the second server for that.

The checks say one of four things, and exit with 0 only for the first two:

| | |
|---|---|
| `PASS` | The logs of both servers show the whole of this one attempt: the switch, every page there, and the old server told that it may let go. The machine did not start again. Each program in it went on, and has read all of its memory back since. What was to break did break, while pages were still coming |
| `EXPECTED_ABORT` | The move was to be called off, as virtax does it, and was. The machine runs on where it was |
| `INCOMPLETE` | Something of this does not show. That is no success, and no proof of a fault either |
| `FAIL` | Something went wrong: a wrong page, a lost order, a machine that started again, or another end than the one expected |

What a check read is kept, and `python3 moves/report.py LOG` gives its verdict again without a server. Our runs are in [evidence/](../evidence/README.md).

## Where it is

In [virtax-straddle](https://github.com/rmonsur/virtax-straddle):

- `worker/kernel/zig/Late.zig`, `coming.zig`: late pages in the host module
- `worker/bin/src/work/late/rule.rs`: when a move ends this way
- `worker/bin/src/work/late/owing.rs`: the worker the machine left, which answers for its pages
- `worker/bin/src/work/late/pulling.rs`, `pulling/rest.rs`: the worker it runs on, and the order it asks in
- `worker/bin/src/work/late/restarted.rs`: going on after a worker started again
- `installer/node/systemd/virtax-worker.service.d/late.conf`: a server that is switched off waits for its last pages
