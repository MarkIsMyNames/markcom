// @vitest-environment jsdom
import { createMemoryRouter, redirect } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { colorSchemeRoutes } from './color-scheme.ts';

enum Browser {
  Light,
  Dark,
}

function open(address: string, browser: Browser) {
  vi.stubGlobal('matchMedia', () => ({ matches: browser === Browser.Dark }));
  return createMemoryRouter(
    [
      {
        path: '/:lang?',
        loader: ({ params }) => (params['lang'] === undefined ? redirect('/en') : null),
        children: colorSchemeRoutes({
          children: [
            { index: true, element: 'front' },
            { path: 'work/:id', element: 'work' },
          ],
        }),
      },
    ],
    { initialEntries: [address] },
  );
}

describe('colorSchemeRoutes', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it.each([
    ['/en', Browser.Dark, '/en/dark', 'dark'],
    ['/en', Browser.Light, '/en/light', 'light'],
    ['/en/work/robot?q=1', Browser.Dark, '/en/dark/work/robot?q=1', 'dark'],
    ['/', Browser.Dark, '/en/dark', 'dark'],
    ['/en/light/work/robot', Browser.Dark, '/en/light/work/robot', 'light'],
  ])('opens %s in browser mode %s as %s', async (address, browser, expected, scheme) => {
    const router = open(address, browser);
    await vi.waitFor(() => {
      const { pathname, search } = router.state.location;
      expect(router.state.initialized).toBe(true);
      expect(`${pathname}${search}`).toBe(expected);
      expect(getComputedStyle(document.documentElement).colorScheme).toBe(scheme);
    });
  });
});
