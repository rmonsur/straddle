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
const [THIN, THICK] = [1, 2];
const lines = data.pgbench;
const top = Math.ceil((Math.max(0, ...lines.flatMap(({ points }) => points.map(([, rate]) => rate))) * ROOM) / 100) * 100;

function options(mode: Mode): ChartGPUOptions {
  return optionsOf({
    mode,
    series: lines.map(({ name, arm, points }) => ({ type: 'line', name: NAMES[arm], id: name, data: points, color: COLOURS[mode][arm], lineStyle: { width: arm === 'none' ? THIN : THICK } })),
    x: { name: 'Seconds since the move was asked for', min: FROM, max: TO, tick: (value) => (value % STEP === 0 ? String(value) : null) },
    y: { name: 'Transactions a second', max: top },
    marks: moment(mode, 0, 'the move is asked for', top * 0.97),
    tip: ({ seriesName, value }) => `${seriesName}<br>${value[0]} s: ${value[1]} a second`,
  });
}

const mean = (rates: number[]): number => Math.round(rates.reduce((sum, rate) => sum + rate, 0) / rates.length);

export function PgbenchChart(): ReactElement | null {
  if (lines.length === 0) return null;
  const rows = lines.map(({ arm, points }) => {
    const [before, since] = [points.filter(([second]) => second < 0), points.filter(([second]) => second >= 0)].map((part) => part.map(([, rate]) => rate));
    return [NAMES[arm], mean(before), mean(since), Math.min(...since)];
  });
  return (
    <Chart
      name="pgbench"
      title="pgbench, before a move and through it"
      about="One run each, over 1 Gbit/s. Each point is the mean of the five seconds after it."
      arms={lines.map(({ arm }): Arm => arm)}
      options={options}
      height={380}
      table={<Table head={['virtax', 'A second, before', 'A second, since', 'Slowest five seconds since']} rows={rows} />}
    />
  );
}
