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

  it.each(['Content-Security-Policy', 'Strict-Transport-Security', 'X-Content-Type-Options'])(
    'sends %s with every page',
    (key: string) => {
      const { headers } = createVercelConfig({ outputDirectory: 'dist', backendUrl: null });
      const everyPage = headers.find(({ source }) => source === '/(.*)');
      expect(everyPage?.headers.map((header) => header.key)).toContain(key);
    },
  );
});
