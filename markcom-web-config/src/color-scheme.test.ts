// @vitest-environment jsdom
import { render } from '@testing-library/react';
import { createElement } from 'react';
import { createMemoryRouter, redirect, RouterProvider } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { COLOR_SCHEME_RULES, colorSchemeRoutes } from './color-scheme.ts';

enum Browser {
  Light,
  Dark,
}

function open(address: string, browser: Browser) {
  vi.stubGlobal('matchMedia', () => ({ matches: browser === Browser.Dark }));
  const page = document.createElement('html');
  const router = createMemoryRouter(
    [
      {
        path: '/:lang?',
        loader: ({ params }) => (params['lang'] === undefined ? redirect('/en') : null),
        children: colorSchemeRoutes({
          documentElement: page,
          layout: null,
          children: [
            { index: true, element: 'front' },
            { path: 'work/:id', element: 'work' },
          ],
        }),
      },
    ],
    { initialEntries: [address] },
  );
  render(createElement(RouterProvider, { router }));
  return { page, router };
}

/** The mode the site's CSS rules give the page; the later, more specific rule wins. */
function cssColorScheme(page: HTMLElement): string | undefined {
  return [...COLOR_SCHEME_RULES].filter(([selector]) => page.matches(selector)).at(-1)?.[1]
    .colorScheme;
}

describe('colorSchemeRoutes', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it.each([
    ['/en', Browser.Dark, '/en/dark'],
    ['/en', Browser.Light, '/en/light'],
    ['/en/work/robot?q=1#top', Browser.Dark, '/en/dark/work/robot?q=1#top'],
    ['/', Browser.Dark, '/en/dark'],
  ])('sends %s to the mode the browser asks for', async (address, browser, expected) => {
    const { router } = open(address, browser);
    await vi.waitFor(() => {
      const { pathname, search, hash } = router.state.location;
      expect(`${pathname}${search}${hash}`).toBe(expected);
    });
  });

  it('keeps the mode in the address, whatever the browser asks for', async () => {
    const { page, router } = open('/en/light/work/robot', Browser.Dark);
    await vi.waitFor(() => {
      expect(cssColorScheme(page)).toBe('light');
    });
    expect(router.state.location.pathname).toBe('/en/light/work/robot');
  });

  it('follows the browser until the mode is known', () => {
    expect(cssColorScheme(document.createElement('html'))).toBe('light dark');
  });
});
