import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { createServer as createViteServer, type ViteDevServer } from 'vite';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { createApiServer } from './vite.js';

const PAGE_PORT = 5199;
const PAGE_URL = `http://localhost:${String(PAGE_PORT)}`;

describe('createApiServer', () => {
  let server: Server;
  let serverUrl: string;
  let page: ViteDevServer;

  beforeAll(async () => {
    server = createServer((request, response) => {
      response.end(JSON.stringify({ host: request.headers.host, origin: request.headers.origin }));
    });
    await new Promise<void>((resolve) => {
      server.listen(0, '127.0.0.1', resolve);
    });
    serverUrl = `http://127.0.0.1:${String((server.address() as AddressInfo).port)}`;
    page = await createViteServer({
      configFile: false,
      logLevel: 'silent',
      server: createApiServer({ apiPath: '/api', serverUrl, pagePort: PAGE_PORT }),
    });
    await page.listen();
  });

  afterAll(async () => {
    await page.close();
    server.close();
  });

  it.each([
    ['vouches for its own page', PAGE_URL, (): string => serverUrl],
    [
      'passes on any other website as it is',
      'http://evil.example',
      (): string => 'http://evil.example',
    ],
  ])('%s', async (_case, origin, expected) => {
    const reply = await fetch(`${PAGE_URL}/api/greeting`, { method: 'POST', headers: { origin } });
    expect(await reply.json()).toEqual({ host: new URL(serverUrl).host, origin: expected() });
  });
});
