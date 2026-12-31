import type { ThemeConfig } from '@chartgpu/chartgpu';
import type { Arm } from '@/lib/runs';

export type Mode = 'light' | 'dark';

/** Checked for colour blindness and contrast on both papers. Colour goes with the virtax that ran, never with rank. A run in which nothing moves is what the others are held against, and has none. */
export const COLOURS: Record<Mode, Record<Arm, string>> = {
  light: { stock: '#c2571a', off: '#4a66b8', on: '#0a8f6c', none: '#6b7280' },
  dark: { stock: '#d9742f', off: '#6f8be0', on: '#1fa37c', none: '#9ca3af' },
};

const PAPER: Record<Mode, { back: string; text: string; axis: string; grid: string }> = {
  light: { back: '#ffffff', text: '#4b5563', axis: '#c9ced4', grid: '#e8ebee' },
  dark: { back: '#121212', text: '#b3b8be', axis: '#3b3f44', grid: '#26292c' },
};

export const paperOf = (mode: Mode): string => PAPER[mode].back;
export const inkOf = (mode: Mode): string => PAPER[mode].text;

export function themeOf(mode: Mode): ThemeConfig {
  const { back, text, axis, grid } = PAPER[mode];
  return {
    backgroundColor: back,
    textColor: text,
    axisLineColor: axis,
    axisTickColor: axis,
    gridLineColor: grid,
    colorPalette: Object.values(COLOURS[mode]),
    fontFamily: 'ui-sans-serif, system-ui, sans-serif',
    fontSize: 12,
  };
}
