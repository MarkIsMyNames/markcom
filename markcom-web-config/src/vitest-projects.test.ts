import { describe, expect, it, vi } from 'vitest';
import { createVitestProjects } from './vitest-projects.ts';

// The real plugin starts Storybook, which needs a site's .storybook folder.
vi.mock('@storybook/addon-vitest/vitest-plugin', () => ({ storybookTest: () => [] }));

function projectNamed(name: string) {
  return createVitestProjects().find((project) => project.test?.name === name);
}

describe('createVitestProjects', () => {
  it('runs unit tests in jsdom without a browser', () => {
    const unit = projectNamed('unit');
    expect(unit?.test?.environment).toBe('jsdom');
    expect(unit?.test?.browser).toBeUndefined();
  });

  it('runs stories in headless Chromium', () => {
    expect(projectNamed('storybook')?.test?.browser).toMatchObject({
      enabled: true,
      headless: true,
      instances: [{ browser: 'chromium' }],
    });
  });
});
