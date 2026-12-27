import type { Page } from '@playwright/test';
import { COLOR_SCHEMES } from './config.js';

/**
 * Runs a check in each mode the open page's CSS offers. The label is empty in light mode and for a
 * site with only one mode, so adding a dark mode renames none of its screenshots.
 */
export async function inEachColorScheme(
  page: Page,
  check: (label: string) => Promise<void>,
): Promise<void> {
  const offered: string = await page.evaluate(
    (): string => getComputedStyle(document.documentElement).colorScheme,
  );
  const hasEveryScheme: boolean = COLOR_SCHEMES.every((scheme: string): boolean =>
    offered.split(' ').includes(scheme),
  );
  if (!hasEveryScheme) {
    await check('');
    return;
  }
  for (const colorScheme of COLOR_SCHEMES) {
    await page.emulateMedia({ colorScheme });
    await check(colorScheme === 'light' ? '' : `--${colorScheme}`);
  }
}
