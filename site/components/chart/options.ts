import type { AnnotationConfig, ChartGPUOptions, SeriesConfig, TooltipParams } from '@chartgpu/chartgpu';
import { inkOf, paperOf, themeOf } from './theme';
import type { Mode } from './theme';

interface Shape {
  mode: Mode;
  series: SeriesConfig[];
  x: { name: string; min: number; max: number; tick: (value: number) => string | null };
  y: { name: string; max: number };
  marks?: AnnotationConfig[];
  tip: (point: TooltipParams) => string;
}

const GRID = { left: 64, right: 20, top: 28, bottom: 48 };

/** What all charts here have in common: one scale, quiet lines, a word for each point. */
export function optionsOf({ mode, series, x, y, marks = [], tip }: Shape): ChartGPUOptions {
  return {
    theme: themeOf(mode),
    grid: GRID,
    gridLines: { vertical: false, horizontal: true },
    legend: { show: false },
    animation: false,
    xAxis: { type: 'value', name: x.name, min: x.min, max: x.max, tickFormatter: x.tick },
    yAxis: { type: 'value', name: y.name, min: 0, max: y.max },
    tooltip: { show: true, trigger: 'item', formatter: (points: TooltipParams | readonly TooltipParams[]) => [points].flat().map((point) => tip(point as TooltipParams)).join('<br>') },
    annotations: marks,
    series,
  };
}

/** A moment, with its name at the top. */
export function moment(mode: Mode, x: number, words: string, top: number, anchor: 'start' | 'end' = 'start'): AnnotationConfig[] {
  const nudge = 6;
  return [
    { type: 'lineX', x, layer: 'belowSeries', style: { color: inkOf(mode), lineWidth: 1, lineDash: [5, 4], opacity: 0.7 } },
    {
      type: 'text',
      position: { space: 'data', x, y: top },
      layer: 'aboveSeries',
      style: { color: inkOf(mode) },
      text: words,
      label: { anchor, offset: [anchor === 'start' ? nudge : -nudge, 0], background: { color: paperOf(mode), opacity: 0.9, padding: 2 } },
    },
  ];
}
