import Link from 'next/link';
import type { ReactElement } from 'react';
import { Recovery } from '@/components/diagram';
import { ServerStage } from '@/components/server-stage';

interface Fact {
  number: string;
  what: string;
}

const CONTROLLER = 'https://github.com/rmonsur/virtax-straddle/tree/92f823e8089b07160d7463775076b9e71d793dc8';

const MOVES: readonly Fact[] = [
  { number: '6 of 6', what: 'migrations completed with post-copy. Stock Virtax and the same fork with post-copy off each aborted all six.' },
  { number: '75.8–76.6 s', what: 'until vx returned. The VM was running on the destination, but it still needed the source.' },
  { number: '112.7–114.3 s', what: 'from the request until the source released the guest’s memory. Both hosts had to stay up until then.' },
];

const DRAINS: readonly Fact[] = [
  { number: '10 passed', what: 'In all ten, the guest stayed up, every page check passed and the cluster waited for the last page. One more trial was incomplete.' },
  { number: '3 recovered', what: 'We killed the worker in the gap four times. Writes stalled for up to 8, 10 and 14 seconds in the recoveries. Our network setup caused a 524-second stall in the incomplete run.' },
  { number: '3 resets', what: 'In three separate trials we forced the source to reboot 3–4 seconds after “drained”. The guest kept running each time.' },
];

function Facts({ facts }: { facts: readonly Fact[] }): ReactElement {
  return (
    <dl className="mt-6 grid gap-x-10 gap-y-6 md:grid-cols-[1fr_1fr_1.2fr]">
      {facts.map(({ number, what }) => (
        <div key={what}>
          <dt className="text-3xl font-semibold tabular-nums tracking-tight">{number}</dt>
          <dd className="mt-1 text-sm text-fd-muted-foreground">{what}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function Page(): ReactElement {
  return (
    <main id="main" className="mx-auto w-full max-w-6xl px-4 pb-20 pt-10 md:pt-14">
      <h1 className="max-w-3xl text-balance text-4xl font-semibold tracking-tight md:text-5xl">The VM is running on the new host. Can you reboot the old one?</h1>
      <p className="mt-4 max-w-3xl text-pretty text-lg text-fd-muted-foreground">
        Not yet. In the run below, the VM needed memory from the old host for 32 seconds after Virtax reported “drained”. Straddle held the reboot until the last page arrived.
      </p>
      <p className="mt-3 max-w-3xl">
        Straddle adds post-copy live migration to Virtax. It lets a compute platform team move a busy VM off a host for a kernel update without restarting the guest.
      </p>
      <p className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm font-medium">
        <a className="underline underline-offset-4" href="https://youtu.be/Poxyvzi9Fm8">Watch the demo (2:48)</a>
        <Link className="underline underline-offset-4" href="/docs#uncut-drain-and-reboot">Watch an uncut drain and reboot (3:42)</Link>
        <Link className="underline underline-offset-4" href="/docs/check-it#try-straddle-locally">Try it locally</Link>
        <Link className="underline underline-offset-4" href="/docs/second-benchmark">Inspect all 44 benchmark runs</Link>
      </p>
      <ServerStage />
      <h2 className="mt-10 border-t pt-8 text-2xl font-semibold">Six migrations finished under sustained writes. Stock Virtax finished none.</h2>
      <p className="mt-3 max-w-3xl">
        One VM can hold up a rolling upgrade. In one stock drain, Virtax retried for 2 hours and 18 minutes. After 37 aborted moves, the VM was still on the host.
      </p>
      <p className="mt-3 max-w-3xl">
        Each round of copying left nearly as many dirty pages as the last. Straddle resumed the VM on the destination and fetched the pages it touched first. The rest followed in the background.
      </p>
      <p className="mt-4 text-sm text-fd-muted-foreground">1 January · Virtax 0.1.23 · entry branch · 1 Gbit/s · Three runs each with four memory writers and stress-ng per build</p>
      <Facts facts={MOVES} />
      <p className="mt-5 max-w-3xl text-sm">
        The six completions used <strong>48.4% less traffic</strong> than the same fork’s six aborts, including the final pages. We calculated this after the runs. The longest gap between writes rose from 373 to 802 ms. All nine pgbench migrations finished with ordinary pre-copy.{' '}
        <Link className="underline" href="/docs/reference/efficiency">Check the six pairs</Link>
      </p>
      <h2 className="mt-10 border-t pt-8 text-2xl font-semibold">What if the source worker dies mid-switch?</h2>
      <p className="mt-3 max-w-3xl">
        The cluster has committed the move. The source worker still has “prepared” on disk. We kill that process in the few milliseconds between those writes.
      </p>
      <p className="mt-3 max-w-3xl">
        On the <a className="underline" href={CONTROLLER}>separate controller branch</a>, the cluster records the source memory dependency in the same operation that moves the VM. A replacement worker can recover that record. The cluster waits for the destination to confirm the last page before it reports “drained”.
      </p>
      <p className="mt-4 text-sm text-fd-muted-foreground">2 January · Trial 004825 · Replay from worker and cluster logs</p>
      <div className="max-w-3xl"><Recovery /></div>
      <p className="mt-4 max-w-3xl font-medium">Both hosts stayed powered on during the worker kill. Losing either host before the last page can still lose the VM.</p>
      <Facts facts={DRAINS} />
      <Link className="mt-4 inline-block text-sm underline" href="/docs/reference/drain-proposal">Inspect all eleven drains</Link>
      <h2 className="mt-10 border-t pt-8 text-2xl font-semibold">One Linux VM, one vCPU on each host</h2>
      <p className="mt-3 max-w-3xl">
        In a separate experiment, two VMMs shared a guest’s memory in 4 KiB pages. Two vCPUs counted primes 1.62–1.75 times as fast as one. A single host reached 1.94–1.96 times its own baseline. File compression slowed down across hosts.{' '}
        <Link className="underline" href="/docs/two-servers">See both hosts and the limits</Link>
      </p>
      <p className="mt-10 flex flex-wrap gap-3">
        <Link className="rounded-md bg-fd-primary px-4 py-2 text-sm font-medium text-fd-primary-foreground" href="/docs">
          Watch the demo and check the code
        </Link>
        <Link className="rounded-md border px-4 py-2 text-sm font-medium" href="/docs/results">
          See the results
        </Link>
      </p>
    </main>
  );
}
