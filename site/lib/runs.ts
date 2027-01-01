import raw from './data.json';

export type Role = 'stock' | 'off' | 'on';
export type Arm = Role | 'none';
/** `apart` has the database on the other server from the start, and nothing moves. */
export type Setting = Arm | 'apart';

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
  wait?: number;
  /** The server's own boot, before and after it was started again. */
  boot?: [string, string];
  /** The machine's boot, and its programs' run. */
  guest?: [string, string | number];
  confirmed?: number;
  max_ms?: number;
}

export interface Announced {
  name: string;
  slot: string;
  workload: 'pgbench' | 'writers' | 'stress';
  rate: string;
  arm: Setting;
  outcome: string;
  vx: number | null;
  said: string;
  /** The second of the load that the draw gave for the move. */
  after_s: string;
  /** For how long the load had run at least when the move was asked for. */
  load_s?: number;
  /** Made outside the plan. The ledger says so before it begins. */
  extra: boolean;
  /** Where the ledger says how it ended. */
  line: number | null;
  stall_ms?: number | null;
  hold_ms?: number;
  tail?: number;
}

/** A run of the second announced benchmark. */
export interface Repeated extends Announced {
  block: string;
  /** What the four programs were held to, in MB/s, or `full`. */
  load: string;
  /** Transactions a second from the move on. */
  rate_since?: number;
  p99?: number;
  /** Whether its move was asked for in its second, with no other machine beside it. */
  comparable: boolean;
}

interface Span {
  rate: number;
  median: number;
  p99: number;
  longest: number;
}

export interface Transactions {
  name: string;
  arm: Arm;
  points: [number, number][];
  /** As the run's own summary has it: before the second of the plan, and from it on. */
  summary: { before: Span; since: Span };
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
  second: Repeated[];
  speed: Speed[];
  pgbench: Transactions[];
}

/** Written by moves/for_site.py from the evidence, which a test compares again. */
export const data = raw as unknown as Data;

export const NAMES: Record<Setting, string> = {
  stock: 'virtax 0.1.23',
  off: 'our build, late pages off',
  on: 'our build, late pages on',
  none: 'nothing moves',
  apart: 'nothing moves, client on the other server',
};

export const runsOf = (group: string): Run[] => data.runs.filter((run) => run.group === group);
