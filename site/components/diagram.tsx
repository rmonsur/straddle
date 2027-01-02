import type { ReactElement } from 'react';
import { basePath } from '@/lib/shared';

interface Props {
  name: string;
  about: string;
  caption: string;
}

/** A drawing in both themes. It scrolls on a narrow screen, so that its words stay readable. */
export function Diagram({ name, about, caption }: Props): ReactElement {
  return (
    <figure className="diagram not-prose my-8 rounded-xl border">
      <div className="overflow-x-auto p-2">
        <img className="min-w-[640px] dark:hidden" src={`${basePath}/img/${name}-light.svg`} alt={about} />
        <img className="hidden min-w-[640px] dark:block" src={`${basePath}/img/${name}-dark.svg`} alt={about} />
      </div>
      <figcaption className="border-t px-4 py-3 text-sm text-fd-muted-foreground">{caption}</figcaption>
    </figure>
  );
}

export function Film(): ReactElement {
  return <video className="my-6 w-full rounded-xl border" controls preload="metadata" src={`${basePath}/straddle.mp4`} />;
}

/** The old worker killed at the worst moment, over and over. */
export function Recovery(): ReactElement {
  return <video className="my-6 w-full rounded-xl border" aria-label="The old worker is killed, and the cluster still knows which memory it owes" autoPlay controls loop muted playsInline src={`${basePath}/recovery.mp4`} />;
}
