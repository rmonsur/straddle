'use client';
import type { ChartGPUOptions } from '@chartgpu/chartgpu';
import type { ReactElement } from 'react';
import { data, NAMES } from '@/lib/runs';
import type { Arm } from '@/lib/runs';
import { Chart } from './chart';
import { moment, optionsOf } from './options';
import { Table } from './table';
import { COLOURS } from './theme';
import type { Mode } from './theme';

const [FROM, TO, STEP] = [-60, 420, 100];
const ROOM = 1.15;
const [WIDTH, THIN] = [2, 1.25];
const lines = data.pgbench;
/** The second of the load that the draw gave. The moves were asked for after it. */
const MARK = Number(data.bench.find(({ workload }) => workload === 'pgbench')?.after_s ?? 0);
const top = Math.ceil((Math.max(0, ...lines.flatMap(({ points }) => points.map(([, rate]) => rate))) * ROOM) / 100) * 100;

function options(mode: Mode): ChartGPUOptions {
  return optionsOf({
    mode,
    series: lines.map(({ name, arm, points }) => ({ type: 'line', name: NAMES[arm], id: name, data: points, color: COLOURS[mode][arm], lineStyle: { width: arm === 'none' ? THIN : WIDTH } })),
    x: { name: `Seconds from the scheduled ${MARK} s mark`, min: FROM, max: TO, tick: (value) => (value % STEP === 0 ? String(value) : null) },
    y: { name: 'Transactions a second', max: top },
    marks: moment(mode, 0, 'scheduled reference', top * 0.97),
    tip: ({ seriesName, value }) => `${seriesName}<br>${value[0]} s: ${value[1]} a second`,
  });
}

export function PgbenchChart(): ReactElement | null {
  if (lines.length === 0) return null;
  const rows = lines.map(({ arm, summary: { before, since } }) => [NAMES[arm], before.rate, since.rate, `${since.median} ms`, `${since.p99} ms`, `${since.longest} ms`, `${Math.max(before.longest, since.longest)} ms`]);
  return (
    <Chart
      name="pgbench"
      title="pgbench, before a move, through it and after"
      about={`One run each, over 1 Gbit/s. Each point is the mean of five seconds. The dashed line is the second that the draw gave, ${MARK} s into the load, for all four. The moves were asked for after it, and exactly when was not written down.`}
      arms={lines.map(({ arm }): Arm => arm)}
      options={options}
      height={380}
      table={<Table head={['virtax', `A second, up to ${MARK} s`, `A second, ${MARK} to 480 s`, 'Median', '99 %', 'Longest that ended then', 'Longest of the whole run']} rows={rows} />}
    />
  );
}
