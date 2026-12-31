import type { ReactElement } from 'react';
import { data, NAMES } from '@/lib/runs';
import { Table } from './table';

const WORDS = { pgbench: 'pgbench', writers: 'four programs' };
const RATES: Record<string, string> = { '1gbit': '1 Gbit/s', '2500mbit': '2.5 Gbit/s' };
/** The ledger's words for an end, for people. */
const ENDS: Record<string, string> = {
  COMPLETE_LATE: 'moved, with late pages',
  COMPLETE_ORDINARY: 'moved the ordinary way',
  POLICY_ABORT: 'called off',
  ABORTED_FOR_ANOTHER_REASON: 'called off for another reason',
  NO_MOVE: 'no move asked for',
  LOSS_OR_CORRUPTION: 'something was lost or wrong',
  INCOMPLETE: 'its record was lost',
  INVALID_SETUP: 'set up wrongly',
};
const PENDING = 'The rules are public and the runs are not made yet. What they show will be here, whatever it is.';

/** A run made once more after a record was lost. The ledger says so before it begins. */
const EXTRA = 'again';

export function BenchTable(): ReactElement {
  if (data.bench.length === 0) return <p>{PENDING}</p>;
  const rows = data.bench.map((run) => [WORDS[run.workload], RATES[run.rate] ?? run.rate, NAMES[run.arm], `${ENDS[run.outcome] ?? run.outcome}${run.slot.startsWith(EXTRA) ? ' (an extra run, outside the plan)' : ''}`, run.vx ? `${run.vx} s` : '', run.hold_ms ? `${Math.round(run.hold_ms)} ms` : '', run.tail ? `${run.tail.toFixed(1)} s` : '']);
  return (
    <div className="not-prose my-6 overflow-x-auto text-sm">
      <Table head={['Workload', 'Network', 'virtax', 'End', 'vx answered', 'Held still', 'Last page, after']} rows={rows} />
    </div>
  );
}
