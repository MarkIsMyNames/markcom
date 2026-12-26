import type { VercelConfig } from '@vercel/config/v1';
import { describe, expect, expectTypeOf, it } from 'vitest';
import { createVercelConfig } from './vercel.ts';

const BACKEND_URL: string = 'https://api.example.com';

describe('createVercelConfig', () => {
  it('fits the config type Vercel publishes', () => {
    expectTypeOf(createVercelConfig).returns.toExtend<VercelConfig>();
  });

  it('serves the folder the site is built to', () => {
    expect(createVercelConfig({ outputDirectory: 'dist', backendUrl: null }).outputDirectory).toBe(
      'dist',
    );
  });

  it('forwards /api to the backend before rewriting pages', () => {
    expect(
      createVercelConfig({ outputDirectory: 'dist', backendUrl: BACKEND_URL }).rewrites,
    ).toMatchObject([
      { source: '/api/:path*', destination: 'https://api.example.com/api/:path*' },
      { destination: '/index.html' },
    ]);
  });

  it('only rewrites pages for a site without a backend', () => {
    expect(
      createVercelConfig({ outputDirectory: 'dist', backendUrl: null }).rewrites,
    ).toMatchObject([{ destination: '/index.html' }]);
  });

  it('refuses a backend URL with a final slash', () => {
    expect(() =>
      createVercelConfig({ outputDirectory: 'dist', backendUrl: `${BACKEND_URL}/` }),
    ).toThrow(Error);
  });

  it('allows scripts and styles only from the site itself', () => {
    const { headers } = createVercelConfig({ outputDirectory: 'dist', backendUrl: null });
    const policy = headers
      .flatMap((rule) => rule.headers)
      .find(({ key }) => key === 'Content-Security-Policy')
      ?.value.split('; ');
    expect(policy).toEqual(expect.arrayContaining(["script-src 'self'", "style-src 'self'"]));
  });

  it('lets browsers keep built assets for good', () => {
    const { headers } = createVercelConfig({ outputDirectory: 'dist', backendUrl: null });
    expect(headers.find(({ source }) => source === '/assets/(.*)')?.headers).toEqual([
      { key: 'Cache-Control', value: 'public, max-age=31536000, immutable' },
    ]);
  });

  it.each(['Content-Security-Policy', 'Strict-Transport-Security', 'X-Content-Type-Options'])(
    'sends %s with every page',
    (key: string) => {
      const { headers } = createVercelConfig({ outputDirectory: 'dist', backendUrl: null });
      const everyPage = headers.find(({ source }) => source === '/(.*)');
      expect(everyPage?.headers.map((header) => header.key)).toContain(key);
    },
  );
});
