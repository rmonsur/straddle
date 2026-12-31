import type { ReactElement } from 'react';

const PLAY = 'M4 2.5v11l9-5.5z';
const PAUSE = 'M4 2.5h3v11H4zM9 2.5h3v11H9z';

export function PlayButton({ playing, onClick }: { playing: boolean; onClick: () => void }): ReactElement {
  return (
    <button type="button" onClick={onClick} aria-label={playing ? 'Pause' : 'Play'} className="stage-play grid size-9 shrink-0 place-items-center rounded-full">
      <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
        <path d={playing ? PAUSE : PLAY} fill="currentColor" />
      </svg>
    </button>
  );
}
