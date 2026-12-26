import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

type Violations = Awaited<ReturnType<AxeBuilder['analyze']>>['violations'];

/** Playwright tests that fail on any axe violation, one for each page path such as `/en/about`. */
export function testPageAccessibility(paths: readonly string[]): void {
  for (const path of paths) {
    test(`${path} has no accessibility violations`, async ({
      page,
    }: {
      page: Page;
    }): Promise<void> => {
      await page.goto(path);
      await page.getByRole('main').waitFor();
      const { violations }: { violations: Violations } = await new AxeBuilder({ page }).analyze();
      expect(violations).toEqual([]);
    });
  }
}
