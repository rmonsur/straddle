import type { ReactElement } from 'react';
import { moments } from '@/lib/drain';

interface Moment {
  at: number;
  what: string;
}

const LIST: Moment[] = [
  { at: moments.drained, what: 'virtax says “drained”' },
  { at: moments.asked, what: 'Told to restart' },
  { at: moments.waits, what: 'It says that it waits' },
  { at: moments.gone, what: 'The last page has gone' },
  { at: moments.down, what: 'Server two goes down' },
  { at: moments.up, what: 'It is up again' },
];

function owed(second: number): string {
  if (second < moments.runs) return 'Server two runs the machine';
  return second < moments.gone ? `Still needed for ${(moments.gone - second).toFixed(1)} s` : 'Nothing is needed from it';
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
        <dt>Server two’s boot</dt>
        <dd className="text-right font-mono">{moments.boot[0]} → {second < moments.up ? '…' : moments.boot[1]}</dd>
        <dt>The machine’s boot</dt>
        <dd className="text-right font-mono">{moments.guest}, the same</dd>
      </dl>
    </div>
  );
}
