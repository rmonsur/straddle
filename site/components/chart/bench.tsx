import type { ReactElement } from 'react';
import { data, NAMES } from '@/lib/runs';
import { Table } from './table';

const WORDS = { pgbench: 'pgbench', writers: 'four programs' };
const PENDING = 'The rules are public and the runs are not made yet. What they show will be here, whatever it is.';

export function BenchTable(): ReactElement {
  if (data.bench.length === 0) return <p>{PENDING}</p>;
  const rows = data.bench.map((run) => [WORDS[run.workload], run.rate, NAMES[run.arm], run.outcome, run.vx ? `${run.vx} s` : '', run.hold_ms ? `${Math.round(run.hold_ms)} ms` : '', run.tail ? `${run.tail.toFixed(1)} s` : '']);
  return (
    <div className="not-prose my-6 overflow-x-auto text-sm">
      <Table head={['Workload', 'Network', 'virtax', 'End', 'vx answered', 'Held still', 'Last page, after']} rows={rows} />
    </div>
  );
}

export function PgbenchChart(): ReactElement | null {
  return null;
}
