import { defineConfig } from 'vitest/config';
import { coverageGate } from './src/vitest.ts';

export default defineConfig({
  test: {
    testTimeout: 60_000, // type-aware linting is slow on first run
    include: ['src/**/*.test.ts'],
    coverage: coverageGate({
      include: ['src/**/*.ts'],
      // visual-setup runs only in a site's own stories
      exclude: ['src/**/*.test.ts', 'src/config.ts', 'src/visual-setup.ts'],
    }),
  },
});
