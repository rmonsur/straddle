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
  { number: '6 of 6', what: 'moves finished with late pages. Stock virtax and the same fork with late pages off each aborted all six.' },
  { number: '76–77 s', what: 'until the move command returned. The longest gap between writes in our full-load writer runs was 0.80 s.' },
  { number: '37–38 s', what: 'from guest resumption until the last page arrived. Both hosts had to stay up during that window.' },
];

const DRAINS: readonly Fact[] = [
  { number: '10 of 10', what: 'counted drains were called drained only after the last page. An eleventh, whose network we had set up wrongly, is incomplete, and published.' },
  { number: '3 recovered', what: '1 incomplete, of four kills in that moment. In the three the guest stayed up, no wrong page was found, and the longest gaps between writes were 8 to 14 s. In the fourth the gap was 524 s.' },
  { number: '3 of 3', what: 'old servers reset 3 to 4 s after “drained”, without shutting down: the guest stayed up.' },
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
      <h1 className="max-w-3xl text-balance text-4xl font-semibold tracking-tight md:text-5xl">Can I turn this server off yet?</h1>
      <p className="mt-4 max-w-2xl text-pretty text-lg text-fd-muted-foreground">
        Virtax can report a worker “drained” while a guest on another host still needs its memory. Straddle lets a busy VM finish migrating and makes an orderly shutdown wait for the last page. Losing either host before then can lose the VM.
      </p>
      <p className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-sm font-medium">
        <Link className="underline underline-offset-4" href="/docs/check-it#try-straddle-locally">Try it locally</Link>
        <Link className="underline underline-offset-4" href="/docs/second-benchmark">Inspect all 44 benchmark runs</Link>
        <Link className="underline underline-offset-4" href="/docs/reference/drain-proposal">Inspect the controller trials</Link>
      </p>
      <ServerStage />
      <h2 className="mt-10 border-t pt-8 text-xl font-semibold">We kill the old worker at the worst possible moment</h2>
      <p className="mt-2 max-w-2xl text-sm text-fd-muted-foreground">
        It dies after the cluster agreed to the switch and before it noted that itself. The cluster remembers what it owed. Replayed from the recorded logs of 2 January, on{' '}
        <a className="underline underline-offset-4" href={CONTROLLER}>a separate branch</a>.{' '}
        <Link className="underline underline-offset-4" href="/docs/reference/drain-proposal">All eleven drains</Link>
      </p>
      <div className="max-w-3xl"><Recovery /></div>
      <Facts facts={DRAINS} />
      <p className="mt-4 max-w-2xl text-sm">
        The servers themselves stayed on until the last page. Losing either one before it can still lose the guest.
      </p>
      <h2 className="mt-10 border-t pt-8 text-xl font-semibold">Full memory load at 1 Gbit/s</h2>
      <p className="mt-2 text-sm text-fd-muted-foreground">
        On 1 January we ran our own writers and stress-ng three times each per build, using virtax 0.1.23.
      </p>
      <Facts facts={MOVES} />
      <p className="mt-10 flex flex-wrap gap-3">
        <Link className="rounded-md bg-fd-primary px-4 py-2 text-sm font-medium text-fd-primary-foreground" href="/docs">
          Judge it in five minutes
        </Link>
        <Link className="rounded-md border px-4 py-2 text-sm font-medium" href="/docs/results">
          See the results
        </Link>
      </p>
    </main>
  );
}
