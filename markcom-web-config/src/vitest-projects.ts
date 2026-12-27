import { storybookTest } from '@storybook/addon-vitest/vitest-plugin';
import { playwright } from '@vitest/browser-playwright';
import type { TestProjectInlineConfiguration } from 'vitest/config';
import type { BrowserInstanceOption } from 'vitest/node';
import { COLOR_SCHEMES } from './config.js';

type InlineTest = NonNullable<TestProjectInlineConfiguration['test']>;

/** Every story in headless Chromium, once for a browser in light mode and once in dark. */
function storyProject(
  name: string,
  test: Pick<InlineTest, 'api' | 'setupFiles'>,
  expectOptions: NonNullable<InlineTest['browser']>['expect'],
): TestProjectInlineConfiguration {
  return {
    extends: true,
    plugins: [storybookTest()],
    test: {
      ...test,
      name,
      browser: {
        enabled: true,
        headless: true,
        ...(expectOptions === undefined ? {} : { expect: expectOptions }),
        instances: COLOR_SCHEMES.map(
          (colorScheme: (typeof COLOR_SCHEMES)[number]): BrowserInstanceOption => ({
            browser: 'chromium',
            name: `${name}-${colorScheme}`,
            provider: playwright({ contextOptions: { colorScheme } }),
          }),
        ),
      },
    },
  };
}

/**
 * The `unit` project (jsdom, translation keys as text), `storybook` (axe on every story, at rest and hovered) and
 * `visual` (every story against its picture in `visual/__snapshots__`).
 */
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
    storyProject(
      'storybook',
      { setupFiles: ['@markcom/web-config/hover-accessibility-setup'] },
      undefined,
    ),
    storyProject(
      'visual',
      // Storybook's add-on stops tests writing files, such as new baselines, unless told otherwise.
      { api: { allowWrite: true }, setupFiles: ['@markcom/web-config/visual-setup'] },
      {
        toMatchScreenshot: {
          comparatorName: 'pixelmatch',
          // 0.1 (the default) lets a colour of similar brightness through; 0.05 still ignores anti-aliasing.
          comparatorOptions: { threshold: 0.05 },
          resolveScreenshotPath: ({
            root,
            arg,
            ext,
          }: {
            root: string;
            arg: string;
            ext: string;
          }): string => `${root}/visual/__snapshots__/${arg}${ext}`,
        },
      },
    ),
  ];
}
