import { describe, expect, it } from 'vitest';
import { APP_URL } from './config.ts';
import { createPlaywrightConfig } from './playwright.ts';

describe('createPlaywrightConfig', () => {
  it('tests the site it serves', () => {
    const config = createPlaywrightConfig();
    expect(config.use?.baseURL).toBe(APP_URL);
    expect(config.webServer).toMatchObject({ url: APP_URL });
  });
});
