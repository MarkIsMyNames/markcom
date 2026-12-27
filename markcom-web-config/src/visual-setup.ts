import { afterEach, expect, type TestContext } from 'vitest';
import { page } from 'vitest/browser';

const DARK: string = 'dark';

/** Compares every story with its baseline. A site without a dark mode gets only the light picture. */
afterEach(async ({ task }: TestContext): Promise<void> => {
  const isDarkRun: boolean = matchMedia(`(prefers-color-scheme: ${DARK})`).matches;
  const schemes: string[] = getComputedStyle(document.documentElement).colorScheme.split(' ');
  if (isDarkRun && !schemes.includes(DARK)) {
    return;
  }
  await document.fonts.ready;
  await expect
    .element(page.elementLocator(document.body))
    .toMatchScreenshot([storyId(task), ...(isDarkRun ? [DARK] : [])].join('-'));
});

/** The Storybook add-on puts the story's id, such as `pages--front`, on every test it makes. */
function storyId({ meta }: TestContext['task']): string {
  if (!('storyId' in meta) || typeof meta.storyId !== 'string') {
    throw new Error('The visual project runs only stories');
  }
  return meta.storyId;
}
