'use client';
import type { ChartGPUInstance, ChartGPUOptions } from '@chartgpu/chartgpu';
import { useTheme } from 'next-themes';
import { useEffect, useRef, useState } from 'react';
import type { ReactElement, ReactNode } from 'react';
import { NAMES } from '@/lib/runs';
import type { Arm } from '@/lib/runs';
import { COLOURS } from './theme';
import type { Mode } from './theme';

interface Props {
  name: string;
  title: string;
  about: string;
  arms: Arm[];
  options: (mode: Mode) => ChartGPUOptions;
  table: ReactNode;
  height?: number;
}

const TALL = 340;

/** Draws with WebGPU into the element. Gives false where the browser has none. */
function useChart(options: Props['options'], mode: Mode | undefined): [React.RefObject<HTMLDivElement | null>, boolean] {
  const place = useRef<HTMLDivElement>(null);
  const [drawn, setDrawn] = useState(true);
  useEffect(() => {
    const element = place.current;
    if (!element || !mode) return;
    let chart: ChartGPUInstance | undefined;
    let gone = false;
    const watch = new ResizeObserver(() => chart?.resize());
    async function draw(into: HTMLDivElement, as: Mode): Promise<void> {
      if (!('gpu' in navigator)) throw new Error('this browser has no WebGPU');
      const { ChartGPU } = await import('@chartgpu/chartgpu');
      const made = await ChartGPU.create(into, options(as));
      if (gone) return made.dispose();
      chart = made;
      watch.observe(into);
      into.dataset.drawn = '';
    }
    // The table below says the same, and is opened where nothing can be drawn.
    draw(element, mode).catch(() => setDrawn(false));
    return () => {
      gone = true;
      watch.disconnect();
      chart?.dispose();
    };
  }, [options, mode]);
  return [place, drawn];
}

function Legend({ arms, mode }: { arms: Arm[]; mode: Mode }): ReactElement {
  return (
    <ul className="m-0 flex list-none flex-wrap gap-x-5 gap-y-1 p-0 text-sm">
      {arms.map((arm) => (
        <li key={arm} className="m-0 flex items-center gap-2 p-0">
          <span aria-hidden="true" className="size-2.5 rounded-sm" style={{ background: COLOURS[mode][arm] }} />
          {NAMES[arm]}
        </li>
      ))}
    </ul>
  );
}

export function Chart({ name, title, about, arms, options, table, height = TALL }: Props): ReactElement {
  const { resolvedTheme } = useTheme();
  const mode: Mode | undefined = resolvedTheme === undefined ? undefined : resolvedTheme === 'dark' ? 'dark' : 'light';
  const [place, drawn] = useChart(options, mode);
  return (
    <figure id={`chart-${name}`} className="chart not-prose my-8 rounded-xl border p-4 md:p-5">
      <figcaption className="mb-3">
        <p className="font-semibold">{title}</p>
        <p className="mt-1 text-sm text-fd-muted-foreground">{about}</p>
      </figcaption>
      {arms.length > 1 && <Legend arms={arms} mode={mode ?? 'light'} />}
      {drawn ? (
        <div ref={place} role="img" aria-label={`${title}. The table below has the numbers.`} className="mt-3 w-full" style={{ height }} />
      ) : (
        <p className="mt-3 text-sm">This browser cannot draw the chart, which needs WebGPU. These are its numbers.</p>
      )}
      <details key={String(drawn)} open={!drawn} className="mt-3 text-sm">
        <summary className="cursor-pointer text-fd-muted-foreground">Numbers</summary>
        <div className="mt-2 overflow-x-auto">{table}</div>
      </details>
    </figure>
  );
}
