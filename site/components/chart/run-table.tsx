import type { ReactElement, ReactNode } from 'react';
import { Table } from './table';

export interface Row {
  key: string;
  /** What tells it from the others, such as its build: one for each of `names`. */
  named: string[];
  measured: ReactNode[];
}

interface Props {
  title?: string;
  names: string[];
  measures: string[];
  rows: Row[];
}

/** One run where there is no room for a table: what it is stays with its times. */
function Card({ names, measures, row }: { names: string[]; measures: string[]; row: Row }): ReactElement {
  return (
    <li className="border-b py-3">
      <p className="font-medium">{row.named.map((name, at) => (at === 0 ? name : `${names[at]} ${name}`)).join(' · ')}</p>
      <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 tabular-nums">
        {measures.map((measure, at) =>
          row.measured[at] === '' ? null : (
            <div key={measure} className="contents">
              <dt className="text-fd-muted-foreground">{measure}</dt>
              <dd>{row.measured[at]}</dd>
            </div>
          ),
        )}
      </dl>
    </li>
  );
}

/** Runs as a table, or one below the other where that would not fit. */
export function RunTable({ title, names, measures, rows }: Props): ReactElement {
  return (
    <section className="not-prose @container my-6 text-sm" aria-label={title}>
      {title && <p className="mb-1 text-base font-semibold">{title}</p>}
      <div className="hidden @2xl:block">
        <Table head={[...names, ...measures]} rows={rows.map((row) => [...row.named, ...row.measured])} />
      </div>
      <ul className="border-t @2xl:hidden">
        {rows.map((row) => (
          <Card key={row.key} names={names} measures={measures} row={row} />
        ))}
      </ul>
    </section>
  );
}
