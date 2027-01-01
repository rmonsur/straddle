# What the last page cost

**Six completed moves used 48.4% less peer traffic than six aborted attempts.** This comparison uses the same Virtax 0.1.23 fork with late pages off and on. It includes all six paired, full-load writer and stress-ng cases in the [1 January benchmark](benchmark-2.md). We chose this analysis after the runs. The scheduled comparison, controls, exceptions and sweep remain unchanged.

![Six matched pairs at 1 Gbit/s. With post-copy the source released guest memory in 112.74–114.27 seconds. With post-copy off the source aborted in 213.65–222.10 seconds.](img/source-release.svg)

*Three runs each with our writers and stress-ng, on two hosts running a fork of virtax 0.1.23. We computed the traffic and chose the 115-second mark after the runs. The longest writer gap at full load grew from 373 to 802 ms. Losing either host before the last page can lose the guest.*

## Stop the replay at 115 seconds

In every enabled run, the destination already had the guest's memory and the old worker had recorded that the destination needed nothing more. At the same elapsed time in each disabled run, the worker had logged three of six copy rounds. All six of those moves eventually aborted, leaving the guest on the source. We picked 115 seconds to illustrate the observed separation. The experiment had no 115-second deadline.

The two endpoints answer different questions. The enabled arm measures **release of this guest's source memory**. The disabled arm measures **abandonment of the move**. An abort never frees the source from running that guest. A host may have other duties, and these observations cannot establish that it is safe to power off the whole host.

## Reproduce from the checkout

```sh
python3 moves/efficiency.py
python3 -m unittest discover moves -p 'test_efficiency.py' -v
```

[The analysis](../moves/efficiency.py) checks the evidence seal, joins the plan, ledger and logs and rejudges the selected attempts. It prints the two slot IDs for each row. The [tests](../moves/test_efficiency.py) also regenerate the figure from those observations and compare it with the published SVG. The [44 original slots](../evidence/2027-01-01-second/plan.tsv) include stock, no-move controls, pgbench and the sweep. This comparison is specifically about the effect of the feature switch under sustained memory pressure.

| Total over three runs per workload | Late pages off | Late pages on |
|---|---:|---:|
| Four writers, traffic in both directions | 73.10 GiB | 38.64 GiB |
| stress-ng, traffic in both directions | 76.23 GiB | 38.48 GiB |
| Both workloads, bytes | 160,340,718,801 | 82,808,731,082 |
| stress-ng bogo operations | 41,926,182 | 55,674,462 |

- **Matching.** In each of the three blocks per workload, the two runs had the same scheduled offset and seed. All 12 passed the timing tolerance. Recorded worker, VMM and host-module hashes match within each pair. Build order rotated. These were separate runs on the same two rented hosts.
- **Clock.** The [timing harness](../moves/timed.py) saved the request timestamp on worker one. Each chosen move originated on that worker. We subtract the request timestamp from the source journal's release or abort timestamp. The move command returned in 75.8–76.6 seconds with late pages on. The guest still depended on the source for roughly 37–38 seconds after resumption. We measured the release directly, without adding intervals from different clocks.
- **Traffic.** Sum the two outbound [peer-class counters](../moves/shaping.py) after subtracting their initial values. The [harness](../moves/attempt.py) reads these before the load and again after the follow-up checks. The totals include both directions, retries, acknowledgements, non-migration peer traffic and the final pages. The windows can differ in length. We did not subtract a background estimate or add payload counters a second time. Divide bytes by 2³⁰ for GiB. The 48.4% is one minus the ratio of byte totals. Each of the six pairs individually used less traffic with late pages enabled.
- **Work completed.** The [stress-ng script](../bench/stress.sh) ran four workers, using the same 360-second setting with verification. Their aggregate bogo count was 32.8% higher with late pages enabled. The enabled guest moved to a different host. CPU throttling, placement and other effects can all contribute. This is specific to this stressor and setup.
- **Cost and limits.** The worst full-load writer gap rose from 373 to 802 ms. A failure of either host during the remaining transfer can lose the VM. All nine pgbench moves used ordinary migration. We make no claim of faster database work, cloud-bill savings, or a speedup against a successful ordinary migration.
