import Link from 'next/link';
import type { ReactElement } from 'react';
import { ServerStage } from '@/components/server-stage';

const FACTS = [
  { number: '84 s', what: 'and the busy machine runs on the new server. virtax 0.1.23 calls the move off after 220 s.' },
  { number: '0.15 s', what: 'is how long it stands still for the switch.' },
  { number: '253,128', what: 'confirmed orders in a Postgres that moved there and back. None is missing.' },
];

export default function Page(): ReactElement {
  return (
    <main id="main" className="mx-auto w-full max-w-6xl px-4 pb-20 pt-10 md:pt-14">
      <h1 className="max-w-3xl text-balance text-4xl font-semibold tracking-tight md:text-5xl">Can I turn this server off yet?</h1>
      <p className="mt-4 max-w-2xl text-pretty text-lg text-fd-muted-foreground">
        virtax can say “drained” while a running machine still needs memory on that server. Straddle finishes a move that virtax calls off, shows what is still owed, and holds up a normal shutdown until the last page has gone. Lose either server before that, and the machine is lost.
      </p>
      <ServerStage />
      <dl className="mt-10 grid gap-x-10 gap-y-6 border-t pt-8 md:grid-cols-[1fr_1fr_1.2fr]">
        {FACTS.map(({ number, what }) => (
          <div key={number}>
            <dt className="text-3xl font-semibold tabular-nums tracking-tight">{number}</dt>
            <dd className="mt-1 text-sm text-fd-muted-foreground">{what}</dd>
          </div>
        ))}
      </dl>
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
