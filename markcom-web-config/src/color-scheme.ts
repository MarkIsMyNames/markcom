import {
  generatePath,
  redirect,
  type LoaderFunctionArgs,
  type NonIndexRouteObject,
  type RouteObject,
} from 'react-router';
import { ColorScheme } from './config.js';

const ADDRESS: string = '/:lang/:scheme/*';

/** Sends `/en/…` to `/en/dark/…` or `/en/light/…`, whichever the browser is set to. */
function addColorScheme({ params, request }: LoaderFunctionArgs): Response | null {
  // languageRoutes adds a missing language first.
  if (params['lang'] === undefined) {
    return null;
  }
  const scheme: ColorScheme =
    matchMedia('(prefers-color-scheme: dark)').matches ? ColorScheme.Dark : ColorScheme.Light;
  return redirect(generatePath(ADDRESS, { ...params, scheme }) + new URL(request.url).search);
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
