import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

/** The role of the element every page puts its content in; axe runs once it has rendered. */
const PAGE_CONTENT_ROLE: Parameters<Page['getByRole']>[0] = 'main';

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
      await page.getByRole(PAGE_CONTENT_ROLE).waitFor();
      const { violations }: { violations: Violations } = await new AxeBuilder({ page }).analyze();
      expect(violations).toEqual([]);
    });
  }
}
