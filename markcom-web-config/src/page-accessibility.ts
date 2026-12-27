import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { inEachColorScheme } from './page-color-schemes.js';

type Violations = Awaited<ReturnType<AxeBuilder['analyze']>>['violations'];

/** Playwright tests that fail on any axe violation, one for each page path such as `/en/about`, in light and dark mode if the site has both. */
export function testPageAccessibility(paths: readonly string[]): void {
  for (const path of paths) {
    test(`${path} has no accessibility violations`, async ({
      page,
    }: {
      page: Page;
    }): Promise<void> => {
      await inEachColorScheme(
        page,
        async (): Promise<void> => {
          await page.goto(path);
          await page.getByRole('main').waitFor();
        },
        async (label: string): Promise<void> => {
          const { violations }: { violations: Violations } = await new AxeBuilder({
            page,
          }).analyze();
          expect.soft(violations, `${path}${label}`).toEqual([]);
        },
      );
    });
  }
}
