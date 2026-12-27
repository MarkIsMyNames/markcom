import { defineConfig, devices, type PlaywrightTestConfig } from '@playwright/test';

import { APP_URL, STORYBOOK_URL } from './config.js';

const SERVER_TIMEOUT_MS: number = 120_000;

export enum SiteServer {
  /** The built Storybook, for the `visual` project. */
  Storybook,
  /** The site itself, built first, for the `e2e` project. */
  App,
}

type WebServer = { command: string; url: string; reuseExistingServer: boolean; timeout: number };

function serve(url: string, preview: string): WebServer {
  return {
    command: `${preview} --port ${new URL(url).port} --strictPort`,
    url,
    reuseExistingServer: !process.env['CI'],
    timeout: SERVER_TIMEOUT_MS,
  };
}

function webServerFor(server: SiteServer): WebServer {
  switch (server) {
    case SiteServer.Storybook:
      return serve(STORYBOOK_URL, 'pnpm exec vite preview --outDir storybook-static');
    case SiteServer.App:
      return serve(APP_URL, 'pnpm run build && pnpm exec vite preview --bypass-lock');
  }
}

export function createPlaywrightConfig(
  servers: readonly SiteServer[] = [SiteServer.Storybook],
): PlaywrightTestConfig {
  return defineConfig({
    forbidOnly: Boolean(process.env['CI']),
    reporter: [['html', { open: 'never' }]],
    // threshold 0.2 (the default) lets a colour of similar brightness through; 0.05 still ignores anti-aliasing.
    expect: { toHaveScreenshot: { animations: 'disabled', caret: 'hide', threshold: 0.05 } },
    projects: [
      {
        name: 'visual',
        // The test is this package's own, so a site keeps only its baselines.
        testDir: import.meta.dirname,
        testMatch: '**/story-screenshots.mjs',
        snapshotPathTemplate: 'visual/__snapshots__/{arg}{ext}',
        use: { ...devices['Desktop Chrome'], baseURL: STORYBOOK_URL },
      },
      {
        name: 'e2e',
        testDir: './e2e',
        use: { ...devices['Desktop Chrome'], baseURL: APP_URL },
      },
    ],
    webServer: servers.map(webServerFor),
  });
}
