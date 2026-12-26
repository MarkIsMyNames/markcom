import { checkInvalidTranslations, checkMissingTranslations } from '@lingual/i18n-check';
import { escape as escapeHtml } from 'es-toolkit';
import { defaultTreeAdapter, parse, type DefaultTreeAdapterTypes } from 'parse5';
import { SitemapStream, streamToPromise } from 'sitemap';
import type { IndexHtmlTransformContext, Plugin } from 'vite';
import { flattenLocale, lookupString, type LocaleRecord, type LocaleSet } from './locales.js';

const HTML_PLACEHOLDER: RegExp = /\{\{[\w:.]+\}\}/g;
const TEXT_ATTRIBUTES: ReadonlySet<string> = new Set([
  'content',
  'title',
  'alt',
  'aria-label',
  'aria-description',
  'placeholder',
]);
// Code, not text a reader sees.
const CODE_ELEMENTS: ReadonlySet<string> = new Set(['script', 'style']);
const HEX_COLOUR: RegExp = /#[0-9a-f]{3,8}\b/gi;
// Storybook and Vitest serve their own HTML through the same Vite config.
const SITE_HTML_PATH: string = '/index.html';
const CHECK_OPTIONS: { format: 'i18next' } = { format: 'i18next' };
const ALLOWED_META_CONTENT: ReadonlySet<string> = new Set(['width=device-width, initial-scale=1']);

function flat(locale: LocaleRecord): Record<string, string> {
  return Object.fromEntries(flattenLocale(locale));
}

function findBlankStrings(locale: LocaleRecord): string[] {
  return [...flattenLocale(locale)]
    .filter(([, value]: [string, string]): boolean => value.trim() === '')
    .map(([key]: [string, string]): string => key);
}

function keysMissingFrom(target: LocaleRecord, source: LocaleRecord): string[] {
  return Object.values(
    checkMissingTranslations(flat(source), { target: flat(target) }, CHECK_OPTIONS),
  ).flat();
}

function findInvalidTranslations(defaultLocale: LocaleRecord, locale: LocaleRecord): string[] {
  return Object.values(
    checkInvalidTranslations(flat(defaultLocale), { locale: flat(locale) }, CHECK_OPTIONS),
  )
    .flat()
    .map(({ key }: { key: string }): string => key);
}

type HtmlNode = DefaultTreeAdapterTypes.ChildNode;

function textOf(node: HtmlNode): string[] {
  if (defaultTreeAdapter.isTextNode(node)) {
    return [node.value];
  }
  if (!defaultTreeAdapter.isElementNode(node) || CODE_ELEMENTS.has(node.tagName)) {
    return [];
  }
  const attributes: string[] = node.attrs
    .filter(({ name }: { name: string }): boolean => TEXT_ATTRIBUTES.has(name))
    .map(({ value }: { value: string }): string => value)
    .filter((value: string): boolean => !ALLOWED_META_CONTENT.has(value));
  const children: HtmlNode[] = defaultTreeAdapter.getChildNodes(node);
  return [...attributes, ...children.flatMap(textOf)];
}

function findLiteralHtmlText(html: string): string[] {
  return parse(html)
    .childNodes.flatMap(textOf)
    .map((text: string): string => text.replace(HTML_PLACEHOLDER, '').trim())
    .filter((text: string): boolean => text !== '');
}

function findHtmlColours(html: string): string[] {
  return [...html.matchAll(HEX_COLOUR)].map(([colour]: RegExpExecArray): string => colour);
}

function findLocaleProblems<Lang extends string, Locale extends LocaleRecord>(
  locales: LocaleSet<Lang, Locale>,
): string[] {
  const defaultFile: string = `${locales.defaultLang}.json`;
  const blank: string[] = findBlankStrings(locales.defaultLocale).map(
    (key: string): string => `${defaultFile}: ${key} is blank`,
  );
  const translations: string[] = locales.langs
    .filter((lang: Lang): boolean => lang !== locales.defaultLang)
    .flatMap((lang: Lang): string[] => {
      const locale: Locale = locales.localeFor(lang);
      const file: string = `${lang}.json`;
      return [
        ...keysMissingFrom(locale, locales.defaultLocale).map(
          (key: string): string => `${file}: ${key} is missing`,
        ),
        ...keysMissingFrom(locales.defaultLocale, locale).map(
          (key: string): string => `${file}: ${key} is not in ${defaultFile}`,
        ),
        ...findInvalidTranslations(locales.defaultLocale, locale).map(
          (key: string): string => `${file}: ${key} has different placeholders from ${defaultFile}`,
        ),
      ];
    });
  return [...blank, ...translations];
}

function findIndexHtmlProblems(html: string): string[] {
  return [
    ...findLiteralHtmlText(html).map(
      (text: string): string => `index.html: "${text}" is literal text; use {{t:key}}`,
    ),
    ...findHtmlColours(html).map(
      (colour: string): string => `index.html: ${colour} is a hard-coded colour; use {{name}}`,
    ),
  ];
}

const PLACEHOLDER: RegExp = /\{\{(t:)?([\w.]+)\}\}/g;
const PLUGIN_NAME: string = 'markcom-locale-html';

export type LocaleHtmlOptions<Lang extends string, Locale extends LocaleRecord> = {
  locales: LocaleSet<Lang, Locale>;
  /** Values for `{{name}}` placeholders, such as the theme colour. */
  values: ReadonlyMap<string, string>;
};

function resolveValue(values: ReadonlyMap<string, string>, name: string): string {
  const value: string | undefined = values.get(name);
  if (value === undefined) {
    throw new Error(`index.html placeholder {{${name}}} has no value`);
  }
  return value;
}

function failOnProblems(problems: readonly string[]): void {
  if (problems.length > 0) {
    throw new Error(`Locale problems:\n${problems.join('\n')}`);
  }
}

/** Replaces every placeholder in index.html, HTML-escaped; fails on an unknown key or value. */
function renderLocaleHtml(
  html: string,
  locale: LocaleRecord,
  values: ReadonlyMap<string, string>,
): string {
  return html.replace(
    PLACEHOLDER,
    (_match: string, localePrefix: string | undefined, key: string): string =>
      escapeHtml(
        localePrefix === undefined ? resolveValue(values, key) : lookupString(locale, key),
      ),
  );
}

/**
 * Fills index.html from the default locale, and stops `vite` and `vite build` when a locale
 * file is incomplete or index.html has text or colours that do not come from a placeholder.
 */
export function localeHtmlPlugin<Lang extends string, Locale extends LocaleRecord>(
  options: LocaleHtmlOptions<Lang, Locale>,
): Plugin {
  const values: ReadonlyMap<string, string> = new Map([
    ['lang', options.locales.defaultLang],
    ...options.values,
  ]);
  return {
    name: PLUGIN_NAME,
    buildStart: (): void => {
      failOnProblems(findLocaleProblems(options.locales));
    },
    transformIndexHtml: {
      // Before Vite adds its own scripts, so the checks see only the site's own markup.
      order: 'pre',
      handler: (html: string, context: IndexHtmlTransformContext): string => {
        if (context.path !== SITE_HTML_PATH) {
          return html;
        }
        failOnProblems(findIndexHtmlProblems(html));
        return renderLocaleHtml(html, options.locales.defaultLocale, values);
      },
    },
  };
}

const SITEMAP_PLUGIN_NAME: string = 'markcom-sitemap';
const SITEMAP_FILE: string = 'sitemap.xml';
const UNMATCHED_LANG: string = 'x-default';

export type SitemapOptions<Lang extends string, Locale extends LocaleRecord> = {
  locales: LocaleSet<Lang, Locale>;
  /** The address of the site's root path, without a final slash, such as `https://example.com`. */
  siteUrl: string;
  /** Each page's path after the language: `''` for the front page, `/about` for `/<lang>/about`. */
  pagePaths: readonly string[];
};

function failOnBadAddresses(siteUrl: string, pagePaths: readonly string[]): void {
  if (siteUrl.endsWith('/')) {
    throw new Error(`Sitemap site URL ends with a slash: ${siteUrl}`);
  }
  const badPath: string | undefined = pagePaths.find(
    (pagePath: string): boolean => pagePath !== '' && !pagePath.startsWith('/'),
  );
  if (badPath !== undefined) {
    throw new Error(`Sitemap page path does not start with a slash: ${badPath}`);
  }
}

/** Writes sitemap.xml with every page in every language, each linked to its other languages. */
export function sitemapPlugin<Lang extends string, Locale extends LocaleRecord>(
  options: SitemapOptions<Lang, Locale>,
): Plugin {
  const { locales, siteUrl, pagePaths }: SitemapOptions<Lang, Locale> = options;
  failOnBadAddresses(siteUrl, pagePaths);
  return {
    name: SITEMAP_PLUGIN_NAME,
    apply: 'build',
    async generateBundle(): Promise<void> {
      const sitemap: SitemapStream = new SitemapStream();
      for (const pagePath of pagePaths) {
        const links: { lang: string; url: string }[] = [
          ...locales.langs.map((lang: Lang): { lang: string; url: string } => ({
            lang,
            url: `${siteUrl}/${lang}${pagePath}`,
          })),
          { lang: UNMATCHED_LANG, url: `${siteUrl}/${locales.defaultLang}${pagePath}` },
        ];
        for (const lang of locales.langs) {
          sitemap.write({ url: `${siteUrl}/${lang}${pagePath}`, links });
        }
      }
      sitemap.end();
      const source: Buffer = await streamToPromise(sitemap);
      this.emitFile({ type: 'asset', fileName: SITEMAP_FILE, source });
    },
  };
}
