'use client';
import { useEffect, useMemo, useRef, useState } from 'react';
import type { ReactElement } from 'react';
import { moments, sceneAt } from '@/lib/drain';
import servers from '@/lib/servers.json';
import { PlayButton } from './play-button';

const LAST = Math.ceil(moments.up) + 5;
const FIRST_SHOWN = 108;
const PACE = 8;
const MS = 1000;

function cssOf(second: number): string {
  const { runsOn, arrived, oldIsDown } = sceneAt(second, servers.chips);
  const chips = Array.from({ length: servers.chips }, (_, chip) => chip);
  const lit = chips.map((chip) => `[data-page="${chip < arrived ? 'one' : 'two'}-${chip}"]`).join(',');
  const away = runsOn === 'one' ? 'two' : 'one';
  const down = oldIsDown ? '.stage [data-server="two"]{opacity:.3}' : '';
  const flows = second < moments.gone ? '' : '.stage [data-cable]{display:none}';
  return `.stage :is(${lit}){--anatomy-top:var(--held-top);--anatomy-shade-0:var(--held-side);--anatomy-shade-1:var(--held-side);--anatomy-shade-2:var(--held-side);--anatomy-shade-3:var(--held-side);--anatomy-mid:var(--held-edge)}.stage [data-guest="${away}"]{display:none}${down}${flows}`;
}

function usePlay(second: number, set: (next: number) => void): [boolean, (on: boolean) => void] {
  const [playing, setPlaying] = useState(false);
  const at = useRef(second);
  at.current = second;
  useEffect(() => {
    if (!playing) return;
    let before = performance.now();
    let frame = requestAnimationFrame(function step(now: number) {
      const next = Math.min(LAST, at.current + ((now - before) / MS) * PACE);
      before = now;
      set(next);
      if (next >= LAST) setPlaying(false);
      else frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, set]);
  return [playing, setPlaying];
}

/** One recorded drain, to be moved through by hand. */
export function ServerStage(): ReactElement {
  const [second, setSecond] = useState(FIRST_SHOWN);
  const [playing, setPlaying] = usePlay(second, setSecond);
  const css = useMemo(() => cssOf(second), [second]);
  const { words } = sceneAt(second, servers.chips);
  const toggle = (): void => {
    if (!playing && second >= LAST) setSecond(0);
    setPlaying(!playing);
  };
  return (
    <figure className="stage iso not-prose my-8 rounded-xl border">
      <style>{css}</style>
      <p className="stage-words px-5 pt-5 text-base font-medium md:text-lg" aria-live={playing ? 'off' : 'polite'}>
        {words}
      </p>
      <div className="px-2 md:px-10" dangerouslySetInnerHTML={{ __html: servers.svg }} />
      <div className="flex items-center gap-4 px-5 pb-4">
        <PlayButton playing={playing} onClick={toggle} />
        <input
          className="stage-range min-w-0 flex-1"
          type="range" min={0} max={LAST} step={0.5} value={second}
          aria-label="Seconds since the drain began" aria-valuetext={`${Math.round(second)} seconds. ${words}`}
          onChange={(event) => {
            setPlaying(false);
            setSecond(Number(event.target.value));
          }}
        />
        <output className="w-14 text-right font-mono text-sm tabular-nums">{Math.round(second)} s</output>
      </div>
      <figcaption className="border-t px-5 py-3 text-xs">
        A drain of 30 December, eight times faster. The moments are measured. Each chip stands for a 32nd of the memory, and how evenly the chips change over is drawn, not measured.
      </figcaption>
    </figure>
  );
}
