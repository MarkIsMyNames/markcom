import { useSyncExternalStore } from 'react';

export enum ColorScheme {
  Light = 'light',
  Dark = 'dark',
}

const STORAGE_KEY: string = 'color-scheme';
const ATTRIBUTE: string = 'data-color-scheme';
const CHANGE_EVENT: string = 'change';

/**
 * The CSS rule for each selector; pass every entry to vanilla-extract's `globalStyle`. Written out
 * rather than read from the theme, because Vite only adapts `light-dark()` for older browsers when
 * it can read these values.
 */
export const COLOR_SCHEME_RULES: ReadonlyMap<string, { colorScheme: string }> = new Map([
  ['html', { colorScheme: 'light dark' }],
  ...Object.values(ColorScheme).map((scheme: ColorScheme): [string, { colorScheme: string }] => [
    `html[${ATTRIBUTE}="${scheme}"]`,
    { colorScheme: scheme },
  ]),
]);

const listeners: Set<() => void> = new Set();

function deviceIsDark(): MediaQueryList {
  return window.matchMedia('(prefers-color-scheme: dark)');
}

function savedColorScheme(): ColorScheme | undefined {
  const saved: string | null = localStorage.getItem(STORAGE_KEY);
  return Object.values(ColorScheme).find(
    (scheme: ColorScheme): boolean => scheme.toString() === saved,
  );
}

function currentColorScheme(): ColorScheme {
  return savedColorScheme() ?? (deviceIsDark().matches ? ColorScheme.Dark : ColorScheme.Light);
}

/** Call before the first render. The CSS follows the device by itself; only a saved choice needs this. */
export function applySavedColorScheme(): void {
  const saved: ColorScheme | undefined = savedColorScheme();
  if (saved !== undefined) {
    document.documentElement.setAttribute(ATTRIBUTE, saved);
  }
}

/** Changes to the other mode and saves it. */
export function switchColorScheme(): void {
  localStorage.setItem(
    STORAGE_KEY,
    currentColorScheme() === ColorScheme.Dark ? ColorScheme.Light : ColorScheme.Dark,
  );
  applySavedColorScheme();
  listeners.forEach((listener: () => void): void => {
    listener();
  });
}

function subscribe(listener: () => void): () => void {
  const device: MediaQueryList = deviceIsDark();
  listeners.add(listener);
  device.addEventListener(CHANGE_EVENT, listener);
  return (): void => {
    listeners.delete(listener);
    device.removeEventListener(CHANGE_EVENT, listener);
  };
}

/** The mode the page is in: the visitor's choice, or else their device's. */
export function useColorScheme(): ColorScheme {
  return useSyncExternalStore(subscribe, currentColorScheme);
}
