'use client';
import { RootProvider } from 'fumadocs-ui/provider/next';
import type { ReactElement, ReactNode } from 'react';
import SearchDialog from '@/components/search';

export function Provider({ children }: { children: ReactNode }): ReactElement {
  return <RootProvider search={{ SearchDialog }}>{children}</RootProvider>;
}
