'use client';
import type { ChartGPUOptions } from '@chartgpu/chartgpu';
import type { ReactElement } from 'react';
import { runsOf } from '@/lib/runs';
import { Chart } from './chart';
import { optionsOf } from './options';
import { Table } from './table';
import { COLOURS } from './theme';
import type { Mode } from './theme';

const runs = runsOf('drain');
const TOP = 150;
const nameOf = (name: string): string => name.replace(/^drain-1230-(\d{6}).*/, '$1');

function options(mode: Mode): ChartGPUOptions {
  const colour = COLOURS[mode];
  return optionsOf({
    mode,
    series: [
      { type: 'bar', name: 'until “drained”', stack: 'drain', barWidth: 24, color: colour.none, data: runs.map((run, n) => [n + 1, run.drain ?? 0]) },
      { type: 'bar', name: 'and still needed', stack: 'drain', barWidth: 24, color: colour.on, data: runs.map((run, n) => [n + 1, run.after_drain ?? 0]) },
    ],
    x: { name: 'Four drains, by trial', min: 0.4, max: runs.length + 0.6, tick: (value) => (runs[value - 1] ? nameOf(runs[value - 1].name) : null) },
    y: { name: 'Seconds since the drain began', max: TOP },
    tip: ({ seriesName, value }) => `${seriesName}: ${value[1]} s`,
  });
}

export function DrainChart(): ReactElement {
  const rows = runs.map((run) => [nameOf(run.name), `${run.drain} s`, `${run.after_drain} s`, run.down ? `${run.down} s` : 'not restarted']);
  return (
    <Chart
      name="drain"
      title="virtax says “drained” before the server is free"
      about="Grey: until virtax said so. Green: how long the machine still needed the server after that."
      arms={[]}
      options={options}
      table={<Table head={['Trial', 'Drained after', 'Last page, after that', 'Went down, after that']} rows={rows} />}
    />
  );
}
