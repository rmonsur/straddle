import type { Metadata } from 'next';
import { Geist, Geist_Mono } from 'next/font/google';
import type { ReactElement, ReactNode } from 'react';
import { Provider } from '@/components/provider';
import { appName } from '@/lib/shared';
import './global.css';

const sans = Geist({ subsets: ['latin'], variable: '--font-geist' });
const mono = Geist_Mono({ subsets: ['latin'], variable: '--font-geist-mono' });

export const metadata: Metadata = {
  title: { default: `${appName}: Post-copy live migration for Virtax`, template: `%s | ${appName}` },
  description: 'When can you reboot the source after a VM moves? Follow a real drain, check the worker logs and compare six sustained-write migrations on Virtax.',
};

export default function Layout({ children }: { children: ReactNode }): ReactElement {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`} suppressHydrationWarning>
      <body className="flex min-h-screen flex-col font-sans">
        <Provider>{children}</Provider>
      </body>
    </html>
  );
}
