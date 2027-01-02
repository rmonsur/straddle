import { Callout } from 'fumadocs-ui/components/callout';
import { Card, Cards } from 'fumadocs-ui/components/card';
import { Step, Steps } from 'fumadocs-ui/components/steps';
import defaultMdxComponents from 'fumadocs-ui/mdx';
import type { MDXComponents } from 'mdx/types';
import { BenchTable } from './chart/bench';
import { SecondTable, SweepTable } from './chart/second';
import { PgbenchChart } from './chart/pgbench';
import { DrainChart } from './chart/drain';
import { SpeedChart } from './chart/speed';
import { Diagram, Film, Recovery } from './diagram';
import { ServerStage } from './server-stage';

const own = { BenchTable, Callout, Card, Cards, Diagram, DrainChart, Film, PgbenchChart, Recovery, SecondTable, ServerStage, SpeedChart, Step, Steps, SweepTable };

export function getMDXComponents(components?: MDXComponents): MDXComponents {
  return { ...defaultMdxComponents, ...own, ...components };
}

export const useMDXComponents = getMDXComponents;
