const CONTENT_SECURITY_POLICY: string = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self'",
  "img-src 'self' data:",
  "font-src 'self'",
  "connect-src 'self'",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
  'upgrade-insecure-requests',
].join('; ');

const SECURITY_HEADERS: ReadonlyMap<string, string> = new Map([
  ['Content-Security-Policy', CONTENT_SECURITY_POLICY],
  ['Strict-Transport-Security', 'max-age=63072000; includeSubDomains; preload'],
  ['X-Content-Type-Options', 'nosniff'],
  ['X-Frame-Options', 'DENY'],
  ['Referrer-Policy', 'strict-origin-when-cross-origin'],
  ['Cross-Origin-Opener-Policy', 'same-origin'],
  ['Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=()'],
]);

export type VercelOptions = {
  /** The folder `vite build` writes to. */
  outputDirectory: string;
  /** The backend `/api` is forwarded to, without a final slash; null for a site without one. */
  backendUrl: string | null;
};

type Rewrite = { source: string; destination: string };
type Header = { key: string; value: string };

/** The part of Vercel's own config this sets; a test checks it against Vercel's type. */
export type VercelSettings = {
  framework: 'vite';
  outputDirectory: string;
  rewrites: Rewrite[];
  headers: { source: string; headers: Header[] }[];
};

/** Vercel settings for a single-page site: security headers, asset caching and page rewrites. */
export function createVercelConfig(options: VercelOptions): VercelSettings {
  const { outputDirectory, backendUrl }: VercelOptions = options;
  if (backendUrl?.endsWith('/')) {
    throw new Error(`Backend URL ends with a slash: ${backendUrl}`);
  }
  return {
    framework: 'vite',
    outputDirectory,
    rewrites: [
      ...(backendUrl === null ?
        []
      : [{ source: '/api/:path*', destination: `${backendUrl}/api/:path*` }]),
      { source: '/((?!api/|assets/).*)', destination: '/index.html' },
    ],
    headers: [
      {
        source: '/(.*)',
        headers: [...SECURITY_HEADERS].map(([key, value]: [string, string]): Header => ({
          key,
          value,
        })),
      },
      {
        // Vite puts a content hash in every asset's name, so a changed file gets a new address.
        source: '/assets/(.*)',
        headers: [{ key: 'Cache-Control', value: 'public, max-age=31536000, immutable' }],
      },
    ],
  };
}
