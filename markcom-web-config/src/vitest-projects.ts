import { storybookTest } from '@storybook/addon-vitest/vitest-plugin';
import { playwright } from '@vitest/browser-playwright';
import type { TestProjectInlineConfiguration } from 'vitest/config';
import type { BrowserInstanceOption } from 'vitest/node';
import { ColorScheme } from './config.js';

/** The `unit` project (jsdom, translation keys as text) and the `storybook` one (axe, light and dark). */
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
          instances: Object.values(ColorScheme).map(
            (colorScheme: ColorScheme): BrowserInstanceOption => ({
              browser: 'chromium',
              name: `storybook-${colorScheme}`,
              provider: playwright({ contextOptions: { colorScheme } }),
            }),
          ),
        },
      },
    },
  ];
}
