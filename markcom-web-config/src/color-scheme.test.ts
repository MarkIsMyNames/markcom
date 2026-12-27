// @vitest-environment jsdom
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  applySavedColorScheme,
  COLOR_SCHEME_RULES,
  ColorScheme,
  switchColorScheme,
  useColorScheme,
} from './color-scheme.ts';

class FakeDevice extends EventTarget {
  matches = false;

  becomeDark(): void {
    this.matches = true;
    this.dispatchEvent(new Event('change'));
  }
}

/** The mode the site's CSS rules give the page; the later, more specific rule wins. */
function cssColorScheme(): string | undefined {
  return [...COLOR_SCHEME_RULES]
    .filter(([selector]) => document.documentElement.matches(selector))
    .at(-1)?.[1].colorScheme;
}

describe('colour scheme', () => {
  let device: FakeDevice;

  beforeEach(() => {
    device = new FakeDevice();
    vi.stubGlobal('matchMedia', () => device);
  });

  afterEach(() => {
    localStorage.clear();
    document.documentElement.removeAttribute('data-color-scheme');
    vi.unstubAllGlobals();
  });

  it('follows the device until the visitor switches', () => {
    const { result } = renderHook(useColorScheme);
    expect(result.current).toBe(ColorScheme.Light);
    act(() => {
      device.becomeDark();
    });
    expect(result.current).toBe(ColorScheme.Dark);
    expect(cssColorScheme()).toBe('light dark');
  });

  it('switches to the other mode and back', () => {
    const { result } = renderHook(useColorScheme);
    act(switchColorScheme);
    expect(result.current).toBe(ColorScheme.Dark);
    expect(cssColorScheme()).toBe('dark');
    act(switchColorScheme);
    expect(result.current).toBe(ColorScheme.Light);
    expect(cssColorScheme()).toBe('light');
  });

  it('applies a saved choice on the next visit', () => {
    switchColorScheme();
    document.documentElement.removeAttribute('data-color-scheme');
    applySavedColorScheme();
    expect(cssColorScheme()).toBe('dark');
  });

  it('ignores a saved value it does not know', () => {
    localStorage.setItem('color-scheme', 'sepia');
    applySavedColorScheme();
    expect(cssColorScheme()).toBe('light dark');
  });
});
