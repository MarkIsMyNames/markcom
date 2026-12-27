import { describe, expect, it, vi } from 'vitest';
import { createVitestProjects } from './vitest-projects.ts';

// The real plugin starts Storybook, which needs a site's .storybook folder.
vi.mock('@storybook/addon-vitest/vitest-plugin', () => ({
  storybookTest: () => ({ name: 'storybook-test' }),
}));

function projectNamed(name: string) {
  return createVitestProjects().find((project) => project.test?.name === name);
}

describe('createVitestProjects', () => {
  it('runs unit tests in jsdom without a browser', () => {
    const unit = projectNamed('unit');
    expect(unit?.test?.environment).toBe('jsdom');
    expect(unit?.test?.browser).toBeUndefined();
  });

  it('gives unit tests translation keys and DOM matchers', () => {
    expect(projectNamed('unit')?.test?.setupFiles).toEqual(
      expect.arrayContaining(['@markcom/i18n/vitest-setup', '@testing-library/jest-dom/vitest']),
    );
  });

  it.each(['storybook', 'visual'])('turns stories into %s tests', (name) => {
    expect(projectNamed(name)?.plugins).toContainEqual({ name: 'storybook-test' });
  });

  it.each(['storybook', 'visual'])(
    'runs %s in headless Chromium in light and dark mode',
    (name) => {
      expect(projectNamed(name)?.test?.browser).toMatchObject({
        enabled: true,
        headless: true,
        instances: [
          { browser: 'chromium', name: `${name}-light` },
          { browser: 'chromium', name: `${name}-dark` },
        ],
      });
    },
  );
});
