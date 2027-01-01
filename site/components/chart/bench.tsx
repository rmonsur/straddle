import type { ReactElement, ReactNode } from 'react';
import { data, NAMES } from '@/lib/runs';
import type { Announced } from '@/lib/runs';
import { Table } from './table';

const WORDS = { pgbench: 'pgbench', writers: 'Four programs', stress: 'stress-ng' };
const RATES: Record<string, string> = { '1gbit': '1\u00a0Gbit/s', '2500mbit': '2.5\u00a0Gbit/s' };
/** The ledger's words for an end, for people. */
export const ENDS: Record<string, string> = {
  COMPLETE_LATE: 'moved, with late pages',
  COMPLETE_ORDINARY: 'moved the ordinary way',
  POLICY_ABORT: 'called off',
  ABORTED_FOR_ANOTHER_REASON: 'called off for another reason',
  NO_MOVE: 'no move asked for',
  LOSS_OR_CORRUPTION: 'something was lost or wrong',
  INVALID_SETUP: 'set up wrongly',
  NOT_RUN: 'not run',
  NOT_BEGUN: 'never begun',
};
const LOST = 'INCOMPLETE';
export const REPOSITORY = 'https://github.com/rmonsur/straddle';
const FILES = `${REPOSITORY}/blob/entry/evidence/2026-12-31-announced`;
export const LINK = 'underline underline-offset-2';

const isLike = (one: Announced, other: Announced): boolean => one.workload === other.workload && one.rate === other.rate && one.arm === other.arm;

/** The ledger's order, but for a run outside the plan: it stands below the one that it repeats. */
function inOrder(): Announced[] {
  const extras = data.bench.filter(({ extra }) => extra);
  const planned = data.bench.filter(({ extra }) => !extra).flatMap((run) => [run, ...extras.filter((extra) => isLike(run, extra))]);
  return [...planned, ...extras.filter((extra) => !planned.includes(extra))];
}

function End({ run }: { run: Announced }): ReactElement {
  if (run.outcome === LOST)
    return (
      <span className="whitespace-nowrap rounded border border-current px-1.5 py-0.5 text-xs font-semibold" title="Its last readings were lost">
        INCOMPLETE
      </span>
    );
  return (
    <>
      {ENDS[run.outcome] ?? run.outcome}
      {run.extra && <span className="block text-xs text-fd-muted-foreground">extra, outside the draw</span>}
    </>
  );
}

function Proof({ run }: { run: Announced }): ReactElement {
  const files = run.name === run.slot ? `${FILES.replace('/blob/', '/tree/')}/lost` : `${FILES}/${run.name}.json.gz`;
  return (
    <span className="whitespace-nowrap">
      {run.line !== null && (
        <a className={LINK} href={`${REPOSITORY}/blob/ledger/ledger.jsonl#L${run.line}`} aria-label={`Ledger line of ${run.slot}`}>
          ledger
        </a>
      )}{' '}
      <a className={LINK} href={files} aria-label={`Files of ${run.slot}`}>
        files
      </a>
    </span>
  );
}

const rowOf = (run: Announced): ReactNode[] => [
  `${WORDS[run.workload]}, ${RATES[run.rate] ?? run.rate}`,
  NAMES[run.arm],
  <End key="end" run={run} />,
  run.vx ? `${run.vx}\u00a0s` : '',
  run.hold_ms ? `${Math.round(run.hold_ms)}\u00a0ms` : '',
  run.tail ? `${run.tail.toFixed(1)}\u00a0s` : '',
  run.stall_ms ? `${run.stall_ms}\u00a0ms` : '',
  run.load_s ? `${run.after_s}\u00a0s; ${Math.floor(run.load_s)}\u00a0s or more` : '',
  <Proof key="proof" run={run} />,
];

export function BenchTable(): ReactElement {
  return (
    <div className="not-prose my-6 overflow-x-auto text-sm">
      <Table head={['Workload', 'virtax', 'End', 'vx answered', 'Held still', 'Last page, after it ran there', 'Longest wait', 'Move drawn for; load had run', 'Proof']} rows={inOrder().map(rowOf)} />
    </div>
  );
}
