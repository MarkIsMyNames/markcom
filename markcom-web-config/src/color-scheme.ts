import {
  redirect,
  type LoaderFunctionArgs,
  type NonIndexRouteObject,
  type RouteObject,
} from 'react-router';
import { ColorScheme } from './config.js';

const LANGUAGE: RegExp = /^\/[^/]+/;

/** Sends `/en/…` to `/en/dark/…` or `/en/light/…`, whichever the browser is set to. */
function addColorScheme({ request }: LoaderFunctionArgs): Response | null {
  const { pathname, search }: URL = new URL(request.url);
  const scheme: ColorScheme =
    matchMedia('(prefers-color-scheme: dark)').matches ? ColorScheme.Dark : ColorScheme.Light;
  const target: string = pathname.replace(LANGUAGE, `$&/${scheme}`);
  // Unchanged without a language, which languageRoutes adds first.
  return target === pathname ? null : redirect(target + search);
}

/** Puts light and dark mode in the address. Use as the children of `languageRoutes`. */
export function colorSchemeRoutes(
  route: Pick<NonIndexRouteObject, 'Component' | 'children'>,
): RouteObject[] {
  return [
    { index: true, loader: addColorScheme },
    { path: '*', loader: addColorScheme },
    ...Object.values(ColorScheme).map((scheme: ColorScheme): RouteObject => ({
      ...route,
      path: scheme,
      loader: (): null => {
        document.documentElement.style.colorScheme = scheme;
        return null;
      },
    })),
  ];
}
