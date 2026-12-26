import { ESLint } from 'eslint';
import { describe, expect, it } from 'vitest';
import { createEslintConfig } from './eslint.ts';

const ROOT: string = new URL('..', import.meta.url).pathname;

const SAMPLE_FILES: string[] = ['src/sample.test.tsx', 'e2e/sample.spec.ts'];

async function ruleIds(code: string, file: string): Promise<(string | null)[]> {
  const eslint: ESLint = new ESLint({
    cwd: ROOT,
    overrideConfigFile: true,
    overrideConfig: [
      ...createEslintConfig({ tsconfigRootDir: ROOT }),
      {
        // The sample test files aren't on disk, so tsconfig.json doesn't cover them.
        languageOptions: {
          parserOptions: { projectService: { allowDefaultProject: SAMPLE_FILES } },
        },
      },
    ],
  });
  const results: ESLint.LintResult[] = await eslint.lintText(code, { filePath: `${ROOT}${file}` });
  return results.flatMap((result) => result.messages.map((message) => message.ruleId));
}

describe('createEslintConfig', () => {
  it.each([
    {
      name: 'a magic number',
      code: 'export const x: number = Math.max(42, 1);\n',
      rule: '@typescript-eslint/no-magic-numbers',
    },
    {
      name: 'an unannotated variable',
      code: 'export const x = 0;\n',
      rule: 'no-restricted-syntax',
    },
    {
      name: 'a never type',
      code: 'export type Impossible = never;\n',
      rule: '@typescript-eslint/no-restricted-types',
    },
    {
      name: 'an async effect',
      code: "import { useEffect } from 'react';\nexport function useLoad(load: () => Promise<void>): void {\n  useEffect(async (): Promise<void> => {\n    await load();\n  }, [load]);\n}\n",
      rule: 'react-hooks/exhaustive-deps',
    },
  ])('reports $name in source', async ({ code, rule }: { code: string; rule: string }) => {
    expect(await ruleIds(code, 'src/eslint.ts')).toContain(rule);
  });

  it.each([
    {
      name: 'a focused unit test',
      code: "import { expect, it } from 'vitest';\nit.only('adds', () => {\n  expect(1).toBe(1);\n});\n",
      file: 'src/vitest.test.ts',
      rule: 'vitest/no-focused-tests',
    },
    {
      name: 'a query taken from render',
      code: "import { render } from '@testing-library/react';\nconst { getByText } = render(null);\ngetByText('x');\n",
      file: 'src/sample.test.tsx',
      rule: 'testing-library/prefer-screen-queries',
    },
    {
      name: 'an unawaited wait in a hook test',
      code: "import { waitFor } from '@testing-library/react';\nwaitFor(() => {\n  expect(1).toBe(1);\n});\n",
      file: 'src/vitest.test.ts',
      rule: 'testing-library/await-async-utils',
    },
    {
      name: 'a checked attribute read by hand',
      code: "import { screen } from '@testing-library/react';\nexpect(screen.getByRole('button')).toHaveProperty('disabled', true);\n",
      file: 'src/sample.test.tsx',
      rule: 'jest-dom/prefer-enabled-disabled',
    },
    {
      name: 'a fixed wait in a browser test',
      code: "import { test } from '@playwright/test';\ntest('waits', async ({ page }) => {\n  await page.waitForTimeout(5);\n});\n",
      file: 'e2e/sample.spec.ts',
      rule: 'playwright/no-wait-for-timeout',
    },
  ])(
    'reports $name',
    async ({ code, file, rule }: { code: string; file: string; rule: string }) => {
      expect(await ruleIds(code, file)).toContain(rule);
    },
  );

  it('accepts a clean snippet', async () => {
    expect(await ruleIds('export const x: number = 1;\n', 'src/eslint.ts')).toEqual([]);
  });

  it('allows a magic number in a test file', async () => {
    expect(await ruleIds('export const x: number = 42;\n', 'src/vitest.test.ts')).toEqual([]);
  });
});
