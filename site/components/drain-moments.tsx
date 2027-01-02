import type { ReactElement } from 'react';
import { moments } from '@/lib/drain';

interface Moment {
  at: number;
  what: string;
}

const LIST: Moment[] = [
  { at: moments.drained, what: 'Virtax reports “drained”' },
  { at: moments.asked, what: 'Reboot requested' },
  { at: moments.waits, what: 'Shutdown waits for pages' },
  { at: moments.gone, what: 'Source releases memory' },
  { at: moments.down, what: 'Source goes offline' },
  { at: moments.up, what: 'Source returns' },
];

function owed(second: number): string {
  if (second < moments.runs) return 'Server two runs the machine';
  return second < moments.gone ? `Still needed for ${(moments.gone - second).toFixed(1)} s` : 'Guest memory transferred';
}

/** What server two still owes at this second, and each thing that was logged. */
export function DrainMoments({ second }: { second: number }): ReactElement {
  return (
    <div className="px-5 pb-5 text-sm lg:pl-0">
      <p className="text-xl font-semibold tabular-nums tracking-tight">{owed(second)}</p>
      <ol className="mt-3">
        {LIST.map(({ at, what }) => (
          <li key={what} className={`flex justify-between gap-4 border-t py-1.5 ${second < at ? 'text-fd-muted-foreground' : 'font-medium'}`}>
            <span>{what}</span>
            <span className="font-mono tabular-nums">+{(at - moments.drained).toFixed(1)} s</span>
          </li>
        ))}
      </ol>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 border-t pt-2">
        <dt>Source boot ID</dt>
        <dd className="text-right font-mono">{moments.boot[0]} → {second < moments.up ? '…' : moments.boot[1]}</dd>
        <dt>Guest boot ID</dt>
        <dd className="text-right font-mono">{moments.guest}, the same</dd>
      </dl>
    </div>
  );
}
