import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { inEachColorScheme } from './page-color-schemes.js';

type StoryEntry = { id: string; type: string };
type StoryIndex = { entries: Record<string, StoryEntry> };

// One test covers every story, so its time has to grow with them.
const STORY_TIMEOUT_MS: number = 10_000;

test('every story matches its baseline', async ({
  page,
  request,
}: {
  page: Page;
  request: APIRequestContext;
}): Promise<void> => {
  const index: StoryIndex = (await (await request.get('/index.json')).json()) as StoryIndex;
  const storyIds: string[] = Object.values(index.entries)
    .filter((entry: StoryEntry): boolean => entry.type === 'story')
    .map((entry: StoryEntry): string => entry.id);

  test.setTimeout(STORY_TIMEOUT_MS * storyIds.length);
  for (const id of storyIds) {
    await test.step(id, async (): Promise<void> => {
      await inEachColorScheme(
        page,
        async (): Promise<void> => {
          await page.goto(`/iframe.html?id=${id}&viewMode=story`);
          // a story in a portal or with a fixed position leaves #storybook-root with no size, so never "visible"
          await page.locator('body.sb-show-main').waitFor({ state: 'attached' });
          await page.evaluate((): Promise<FontFaceSet> => document.fonts.ready);
        },
        async (label: string): Promise<void> => {
          await expect.soft(page).toHaveScreenshot(`${id}${label}.png`, { fullPage: true });
        },
      );
    });
  }
});
