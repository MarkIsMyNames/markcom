import { storybookTest } from '@storybook/addon-vitest/vitest-plugin';
import { playwright } from '@vitest/browser-playwright';
import type { TestProjectInlineConfiguration } from 'vitest/config';

type StoryBrowser = { browser: 'chromium' | 'firefox' | 'webkit' };

function storyBrowsers(): StoryBrowser[] {
  const everywhere: StoryBrowser[] = [{ browser: 'chromium' }, { browser: 'firefox' }];
  // Playwright's WebKit runs on only some Linux distributions, CI's among them.
  return process.env['CI'] ? [...everywhere, { browser: 'webkit' }] : everywhere;
}

/** The `unit` project (jsdom, translation keys as text) and the `storybook` one (axe, in real browsers). */
export function createVitestProjects(): TestProjectInlineConfiguration[] {
  return [
    {
      extends: true,
      test: {
        name: 'unit',
        globals: true,
        environment: 'jsdom',
        setupFiles: ['@testing-library/jest-dom/vitest', '@markcom/i18n/vitest-setup'],
        include: ['src/**/*.test.{ts,tsx}'],
      },
    },
    {
      extends: true,
      plugins: [storybookTest()],
      test: {
        name: 'storybook',
        browser: {
          enabled: true,
          headless: true,
          provider: playwright(),
          instances: storyBrowsers(),
        },
      },
    },
  ];
}
