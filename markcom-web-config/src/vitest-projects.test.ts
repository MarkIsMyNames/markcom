import { afterEach, describe, expect, it, vi } from 'vitest';
import { createVitestProjects } from './vitest-projects.ts';

// The real plugin starts Storybook, which needs a site's .storybook folder.
vi.mock('@storybook/addon-vitest/vitest-plugin', () => ({
  storybookTest: () => ({ name: 'storybook-test' }),
}));

function projectNamed(name: string) {
  return createVitestProjects().find((project) => project.test?.name === name);
}

describe('createVitestProjects', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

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

  it('turns stories into tests', () => {
    expect(projectNamed('storybook')?.plugins).toContainEqual({ name: 'storybook-test' });
  });

  it.each([
    { place: 'CI', ci: 'true', browsers: ['chromium', 'firefox', 'webkit'] },
    { place: 'a local run', ci: '', browsers: ['chromium', 'firefox'] },
  ])(
    'runs stories headless in $browsers in $place',
    ({ ci, browsers }: { ci: string; browsers: string[] }) => {
      vi.stubEnv('CI', ci);
      expect(projectNamed('storybook')?.test?.browser).toMatchObject({
        enabled: true,
        headless: true,
        instances: browsers.map((browser) => ({ browser })),
      });
    },
  );
});
