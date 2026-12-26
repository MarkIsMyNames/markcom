import { storybookTest } from '@storybook/addon-vitest/vitest-plugin';
import { playwright } from '@vitest/browser-playwright';
import type { TestProjectInlineConfiguration } from 'vitest/config';

/** The `unit` project (jsdom, translation keys as text) and the `storybook` one (axe, in every browser engine). */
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
          instances: [{ browser: 'chromium' }, { browser: 'firefox' }, { browser: 'webkit' }],
        },
      },
    },
  ];
}
