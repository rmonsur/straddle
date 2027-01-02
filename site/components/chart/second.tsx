import type { ReactElement, ReactNode } from 'react';
import { data, NAMES } from '@/lib/runs';
import type { Repeated } from '@/lib/runs';
import { ENDS, LINK, REPOSITORY } from './bench';
import { RunTable } from './run-table';

const WORDS = { writers: 'Our four programs', stress: 'stress-ng', pgbench: 'pgbench' };
const WORKLOADS = ['writers', 'stress', 'pgbench'] as const;
const ARMS = ['stock', 'off', 'on', 'none', 'apart'];
const SWEEP = 'sweep';
const FILES = `${REPOSITORY}/blob/entry/evidence/2027-01-01-second`;
const LEDGER = `${REPOSITORY}/blob/ledger/second.jsonl`;

const unit = (value: number | null | undefined, name: string, digits = 0): string => (value ? `${value.toFixed(digits)}\u00a0${name}` : '');
const byBuild = (one: Repeated, other: Repeated): number => ARMS.indexOf(one.arm) - ARMS.indexOf(other.arm) || one.block.localeCompare(other.block);
const byLoad = (one: Repeated, other: Repeated): number => Number(one.load) - Number(other.load) || byBuild(one, other);

function Proof({ run }: { run: Repeated }): ReactElement {
  return (
    <span className="whitespace-nowrap">
      {run.line !== null && (
        <a className={LINK} href={`${LEDGER}#L${run.line}`} aria-label={`Ledger line of ${run.slot}`}>
          ledger
        </a>
      )}{' '}
      {run.name !== run.slot && (
        <a className={LINK} href={`${FILES}/${run.name}.json.gz`} aria-label={`Files of ${run.slot}`}>
          files
        </a>
      )}
    </span>
  );
}

const measured = (run: Repeated): ReactNode[] => [
  `${ENDS[run.outcome] ?? run.outcome}${run.comparable ? '' : ', times left out'}`,
  unit(run.vx, 's', 1),
  unit(run.hold_ms, 'ms'),
  unit(run.tail, 's', 1),
  unit(run.stall_ms, 'ms'),
  <Proof key="proof" run={run} />,
];
const MEASURED = ['End', 'vx answered', 'Held still', 'Last page, after it ran there', 'Longest wait', 'Proof'];

/** Each run of the three blocks: a table for each workload, by build. */
export function SecondTable(): ReactElement {
  return (
    <>
      {WORKLOADS.map((workload) => {
        const runs = data.second.filter((run) => run.workload === workload && run.block !== SWEEP).sort(byBuild);
        const rows = runs.map((run) => ({ key: run.slot, named: [NAMES[run.arm], run.block], measured: measured(run) }));
        return <RunTable key={workload} title={WORDS[workload]} names={['virtax', 'Block']} measures={MEASURED} rows={rows} />;
      })}
    </>
  );
}

/** The four programs, held to one speed after another. */
export function SweepTable(): ReactElement {
  const runs = data.second.filter(({ block }) => block === SWEEP).sort(byLoad);
  const rows = runs.map((run) => ({ key: run.slot, named: [NAMES[run.arm], `${run.load}\u00a0MB/s`], measured: measured(run) }));
  return <RunTable names={['virtax', 'Written']} measures={MEASURED} rows={rows} />;
}
