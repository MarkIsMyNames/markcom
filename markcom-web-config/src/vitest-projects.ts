import { storybookTest } from '@storybook/addon-vitest/vitest-plugin';
import { playwright } from '@vitest/browser-playwright';
import type { TestProjectInlineConfiguration } from 'vitest/config';
import type { BrowserInstanceOption } from 'vitest/node';
import { COLOR_SCHEMES } from './config.js';

/** The `unit` project (jsdom, translation keys as text) and the `storybook` one (axe at rest and hovered, Chromium,
 * light and dark mode). */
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
        setupFiles: ['@markcom/web-config/hover-accessibility-setup'],
        browser: {
          enabled: true,
          headless: true,
          instances: COLOR_SCHEMES.map(
            (colorScheme: (typeof COLOR_SCHEMES)[number]): BrowserInstanceOption => ({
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
