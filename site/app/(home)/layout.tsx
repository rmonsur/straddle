import { HomeLayout } from 'fumadocs-ui/layouts/home';
import type { ReactElement, ReactNode } from 'react';
import { baseOptions } from '@/lib/layout.shared';

export default function Layout({ children }: { children: ReactNode }): ReactElement {
  const links = [
    { text: 'Results', url: '/docs/results' },
    { text: 'How it works', url: '/docs/how-it-works' },
    { text: 'Check it yourself', url: '/docs/check-it' },
  ];
  return (
    <HomeLayout {...baseOptions()} links={links}>
      {children}
    </HomeLayout>
  );
}
