'use client';
import type { ChartGPUOptions } from '@chartgpu/chartgpu';
import type { ReactElement } from 'react';
import { data, NAMES, runsOf } from '@/lib/runs';
import type { Role } from '@/lib/runs';
import { Chart } from './chart';
import { moment, optionsOf } from './options';
import { Table } from './table';
import { COLOURS } from './theme';
import type { Mode } from './theme';

const [FROM, TO, TOP] = [-20, 250, 700];
const EVERY = 50;
const ARMS: Role[] = ['stock', 'off', 'on'];
const lines = data.speed.map((line) => ({ ...line, points: line.points.filter(([second]) => second <= TO) }));
const answers = runsOf('compared');
const meanVx = (role: Role): number => {
  const times = answers.filter((run) => run.role === role).map((run) => run.vx ?? 0);
  return times.reduce((sum, time) => sum + time, 0) / times.length;
};

function options(mode: Mode): ChartGPUOptions {
  return optionsOf({
    mode,
    series: lines.map(({ name, role, set, points }) => ({ type: 'line', name: `${NAMES[role]}, set ${set}`, id: name, data: points, color: COLOURS[mode][role], lineStyle: { width: 2 } })),
    x: { name: 'Seconds since the move began', min: FROM, max: TO, tick: (value) => (value % EVERY === 0 ? String(value) : null) },
    y: { name: 'MB/s, all four programs', max: TOP },
    marks: [...moment(mode, meanVx('on'), 'ours runs on the new server', TOP * 0.97), ...moment(mode, meanVx('stock'), 'virtax calls it off', TOP * 0.97, 'end')],
    tip: ({ seriesName, value }) => `${seriesName}<br>${value[0]} s: ${value[1]} MB/s`,
  });
}

const slowest = (points: [number, number][]): number => Math.min(...points.map(([, rate]) => rate));
const normal = (points: [number, number][]): string => {
  const usual = points.filter(([second]) => second < 0).reduce((sum, [, rate], _, all) => sum + rate / all.length, 0);
  const slow = points.filter(([second, rate]) => second > 0 && rate < usual * 0.9);
  return `${Math.max(...slow.map(([second]) => second))} s`;
};

export function SpeedChart(): ReactElement {
  const rows = lines.map(({ name, role, set, points }) => [NAMES[role], set, slowest(points), normal(points), answers.find((run) => run.name === name)?.mode === 'late' ? 'moved' : 'called off']);
  return (
    <Chart
      name="speed"
      title="How fast the programs in the machine write, through a move"
      about="Nine moves of a new machine each, over 1 Gbit/s. Each point is the mean of the ten seconds after it."
      arms={ARMS}
      options={options}
      height={380}
      table={<Table head={['virtax', 'Set', 'Slowest, MB/s', 'Below 90 % of usual until', 'End']} rows={rows} />}
    />
  );
}
