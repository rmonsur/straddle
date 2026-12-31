import raw from './data.json';

export type Role = 'stock' | 'off' | 'on';
export type Arm = Role | 'none';

export interface Run {
  group: string;
  name: string;
  role: Role;
  verdict: string;
  mode: string;
  vx: number | null;
  hold_ms?: number;
  tail?: number;
  gap_ms?: number;
  drain?: number;
  after_drain?: number;
  asked?: number;
  down?: number;
  up?: number;
  confirmed?: number;
  max_ms?: number;
}

export interface Announced {
  name: string;
  slot: string;
  workload: 'pgbench' | 'writers';
  rate: string;
  arm: Arm;
  outcome: string;
  vx: number | null;
  said: string;
  hold_ms?: number;
  tail?: number;
}

export interface Transactions {
  name: string;
  arm: Arm;
  points: [number, number][];
}

export interface Speed {
  name: string;
  role: Role;
  set: string;
  points: [number, number][];
}

interface Data {
  counts: Record<string, number>;
  runs: Run[];
  bench: Announced[];
  speed: Speed[];
  pgbench: Transactions[];
}

/** Written by moves/for_site.py from the evidence, which a test compares again. */
export const data = raw as unknown as Data;

export const NAMES: Record<Arm, string> = {
  stock: 'virtax 0.1.23',
  off: 'our build, late pages off',
  on: 'our build, late pages on',
  none: 'nothing moves',
};

export const runsOf = (group: string): Run[] => data.runs.filter((run) => run.group === group);
