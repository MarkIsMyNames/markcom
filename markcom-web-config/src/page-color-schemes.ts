import type { Page } from '@playwright/test';
import { COLOR_SCHEMES } from './config.js';

/**
 * Opens a page as a browser set to each mode and runs a check in every mode the page then has. The
 * label is empty in light mode, so adding a dark mode renames none of a site's screenshots.
 */
export async function inEachColorScheme(
  page: Page,
  open: () => Promise<void>,
  check: (label: string) => Promise<void>,
): Promise<void> {
  for (const colorScheme of COLOR_SCHEMES) {
    await page.emulateMedia({ colorScheme });
    await open();
    if (colorScheme === 'light') {
      await check('');
    } else if (await hasColorScheme(page, colorScheme)) {
      await check(`--${colorScheme}`);
    }
  }
}

async function hasColorScheme(page: Page, colorScheme: string): Promise<boolean> {
  const offered: string = await page.evaluate(
    (): string => getComputedStyle(document.documentElement).colorScheme,
  );
  return offered.split(' ').includes(colorScheme);
}
