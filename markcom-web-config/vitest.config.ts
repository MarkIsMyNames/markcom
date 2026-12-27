import { defineConfig } from 'vitest/config';
import { coverageGate } from './src/vitest.ts';

export default defineConfig({
  test: {
    testTimeout: 60_000, // type-aware linting is slow on first run
    include: ['src/**/*.test.ts'],
    coverage: coverageGate({
      include: ['src/**/*.ts'],
      // these run only in a site's own stories, which Vitest can't cover here
      exclude: [
        'src/**/*.test.ts',
        'src/config.ts',
        'src/*-setup.ts',
        'src/page-color-schemes.ts',
        'src/story-screenshots.ts',
      ],
    }),
  },
});
