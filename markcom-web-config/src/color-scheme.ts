import { createElement, type ComponentType, type ReactElement } from 'react';
import {
  Navigate,
  useLocation,
  useParams,
  type Location,
  type Params,
  type RouteObject,
} from 'react-router';

export enum ColorScheme {
  Light = 'light',
  Dark = 'dark',
}

const ATTRIBUTE: string = 'data-color-scheme';
const REST_OF_PATH: string = '*';

/**
 * The CSS rule for each selector; pass every entry to vanilla-extract's `globalStyle`. Written out
 * rather than read from the theme, because Vite only adapts `light-dark()` for older browsers when
 * it can read these values.
 */
export const COLOR_SCHEME_RULES: ReadonlyMap<string, { colorScheme: string }> = new Map([
  ['html', { colorScheme: 'light dark' }],
  ...Object.values(ColorScheme).map((scheme: ColorScheme): [string, { colorScheme: string }] => [
    `html[${ATTRIBUTE}="${scheme}"]`,
    { colorScheme: scheme },
  ]),
]);

export type ColorSchemeRoutesOptions = {
  /** Whether the browser asks for dark: `() => matchMedia('(prefers-color-scheme: dark)').matches`. */
  prefersDark: () => boolean;
  /** Gets the mode for the CSS rules: `document.documentElement`. */
  documentElement: Pick<Element, 'setAttribute'>;
  /** Renders around every page; its Outlet shows the children. */
  layout: ComponentType | null;
  children: RouteObject[];
};

/**
 * The `light/…` and `dark/…` routes; an address without a mode gets the browser's. Works as the
 * children of `languageRoutes`, giving `/en/dark/…`.
 */
export function colorSchemeRoutes(options: ColorSchemeRoutesOptions): RouteObject[] {
  // A component, not a loader: a parent's redirect, such as to a language, has to come first.
  function AddColorScheme(): ReactElement {
    const { [REST_OF_PATH]: rest = '' }: Readonly<Params> = useParams();
    const { search, hash }: Location = useLocation();
    const scheme: ColorScheme = options.prefersDark() ? ColorScheme.Dark : ColorScheme.Light;
    const pathname: string = `${rest === '' ? '.' : '..'}/${[scheme, rest].filter(Boolean).join('/')}`;
    return createElement(Navigate, { to: { pathname, search, hash }, replace: true });
  }

  return [
    ...Object.values(ColorScheme).map((scheme: ColorScheme): RouteObject => ({
      path: scheme,
      Component: options.layout,
      loader: (): null => {
        options.documentElement.setAttribute(ATTRIBUTE, scheme);
        return null;
      },
      children: options.children,
    })),
    // The language's own address is a better match than a path with nothing after it.
    { index: true, Component: AddColorScheme },
    { path: REST_OF_PATH, Component: AddColorScheme },
  ];
}
