import { defineConfig, devices, type PlaywrightTestConfig } from '@playwright/test';

import { APP_URL } from './config.js';

const SERVER_TIMEOUT_MS: number = 120_000;

/** Runs a site's `e2e/` tests in Chromium against the site itself, built first. */
export function createPlaywrightConfig(): PlaywrightTestConfig {
  return defineConfig({
    forbidOnly: Boolean(process.env['CI']),
    reporter: [['html', { open: 'never' }]],
    testDir: './e2e',
    use: { ...devices['Desktop Chrome'], baseURL: APP_URL },
    webServer: {
      command: `pnpm run build && pnpm exec vite preview --bypass-lock --port ${new URL(APP_URL).port} --strictPort`,
      url: APP_URL,
      reuseExistingServer: !process.env['CI'],
      timeout: SERVER_TIMEOUT_MS,
    },
  });
}
