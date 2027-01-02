import { runsOf } from './runs';

const FILMED = 'drain-1230-133646-1gbit-reboot';

/** The moments of one recorded drain, in seconds since it was asked for. */
export interface Moments {
  trial: string;
  runs: number;
  drained: number;
  asked: number;
  gone: number;
  down: number;
  up: number;
  /** When it first said that it waits. */
  waits: number;
  boot: [string, string];
  guest: string;
}

function filmed(): Moments {
  const run = runsOf('drain').find(({ name }) => name === FILMED);
  if (!run?.drain || !run.after_drain || !run.tail || !run.asked || !run.down || !run.up || !run.wait || !run.boot || !run.guest) throw new Error(`${FILMED} is not whole`);
  const gone = run.drain + run.after_drain;
  return { trial: FILMED, waits: run.drain + run.wait, boot: run.boot, guest: run.guest[0], runs: gone - run.tail, drained: run.drain, asked: run.drain + run.asked, gone, down: run.drain + run.down, up: run.drain + run.up };
}

export const moments = filmed();

export interface Scene {
  runsOn: 'one' | 'two';
  arrived: number;
  oldIsDown: boolean;
  words: string;
}

const PHASES: { until: number; words: string }[] = [
  { until: moments.runs, words: 'Its memory is copied while it runs on server two. The copies go stale.' },
  { until: moments.drained, words: 'It runs on server one. Most of its memory is still on server two.' },
  { until: moments.asked, words: 'Virtax reports “drained”. The VM on server one still needs pages from server two.' },
  { until: moments.gone, words: 'Server two is told to restart. It waits for the last page.' },
  { until: moments.down, words: 'The last page has gone. Server two is free.' },
  { until: moments.up, words: 'Server two reboots. The guest keeps running on server one.' },
];
const AFTER = 'Server two is back. The guest boot ID is unchanged.';

export function sceneAt(second: number, chips: number): Scene {
  const share = (second - moments.runs) / (moments.gone - moments.runs);
  return {
    runsOn: second < moments.runs ? 'two' : 'one',
    arrived: Math.floor(Math.min(1, Math.max(0, share)) * chips),
    oldIsDown: second >= moments.down && second < moments.up,
    words: PHASES.find(({ until }) => second < until)?.words ?? AFTER,
  };
}
