import type { ClientRequest, IncomingMessage } from 'node:http';
import type { HttpProxy, ServerOptions } from 'vite';

export type ApiServerOptions = {
  /** The path that the page's API requests start with, such as `/api`. */
  apiPath: string;
  /** The address of the running server, such as `http://127.0.0.1:8080`. */
  serverUrl: string;
  /** The port the development page is served on. */
  pagePort: number;
};

/**
 * Vite's `server`: forwards API requests to a server that accepts only its own page, such as one
 * behind markcom's `OwnOriginOnly`. It vouches for the development page and for no other website.
 */
export function createApiServer({ apiPath, serverUrl, pagePort }: ApiServerOptions): ServerOptions {
  const pageUrl: string = `http://localhost:${String(pagePort)}`;
  return {
    port: pagePort,
    strictPort: true,
    proxy: {
      [apiPath]: {
        target: serverUrl,
        changeOrigin: true,
        configure: (proxy: HttpProxy.ProxyServer): void => {
          proxy.on('proxyReq', (forwarded: ClientRequest, { headers }: IncomingMessage): void => {
            if (headers.origin === pageUrl) {
              forwarded.setHeader('origin', serverUrl);
            }
          });
        },
      },
    },
  };
}
