import { describe, expect, it } from 'vitest';
import { APP_URL, STORYBOOK_URL } from './config.ts';
import { createPlaywrightConfig, SiteServer } from './playwright.ts';

describe('createPlaywrightConfig', () => {
  it.each([
    { name: 'visual', baseURL: STORYBOOK_URL },
    { name: 'e2e', baseURL: APP_URL },
  ])('has a $name project on $baseURL', ({ name, baseURL }: { name: string; baseURL: string }) => {
    const project = createPlaywrightConfig().projects?.find((p) => p.name === name);
    expect(project?.use?.baseURL).toBe(baseURL);
  });

  it('waits for only storybook to serve by default', () => {
    expect(createPlaywrightConfig().webServer).toMatchObject([{ url: STORYBOOK_URL }]);
  });

  it('waits for every server it is given', () => {
    expect(createPlaywrightConfig([SiteServer.Storybook, SiteServer.App]).webServer).toMatchObject([
      { url: STORYBOOK_URL },
      { url: APP_URL },
    ]);
  });
});
