import en from '../e2e/site/locales/en.json' with { type: 'json' };
import ga from '../e2e/site/locales/ga.json' with { type: 'json' };
import { locales } from '../e2e/site/locales.ts';
import { build, type IndexHtmlTransformContext, type Rolldown } from 'vite';
import { LocaleSet, type LocaleRecord } from './locales.ts';
import { localeHtmlPlugin, sitemapPlugin } from './vite.ts';

/** Calls the plugin's hooks directly, as Vite would. */
function plugin(site: LocaleSet<string, LocaleRecord>) {
  const hooks = localeHtmlPlugin({ locales: site, values: new Map([['colour', 'white']]) });
  return {
    buildStart: (hooks.buildStart as () => void).bind(hooks),
    transform: (html: string, path = '/index.html') =>
      (
        hooks.transformIndexHtml as {
          handler: (html: string, context: IndexHtmlTransformContext) => string;
        }
      ).handler(html, { path, filename: `/site${path}` }),
  };
}

describe('localeHtmlPlugin', () => {
  it('fills index.html from the default locale, escaped, with its language and values', () => {
    expect(
      plugin(locales).transform(
        '<html lang="{{lang}}"><meta name="viewport" content="width=device-width, initial-scale=1" />' +
          '<meta content="{{colour}}" /><title>{{t:meta.title}}</title>',
      ),
    ).toBe(
      '<html lang="en"><meta name="viewport" content="width=device-width, initial-scale=1" />' +
        '<meta content="white" /><title>Languages &amp; routing test site</title>',
    );
  });

  it('names every literal text and colour in index.html', () => {
    expect(() =>
      plugin(locales).transform('<title>My Site</title><img alt="A photo" /><b style="#fff">'),
    ).toThrow(
      [
        'Locale problems:',
        'index.html: "My Site" is literal text; use {{t:key}}',
        'index.html: "A photo" is literal text; use {{t:key}}',
        'index.html: #fff is a hard-coded colour; use {{name}}',
      ].join('\n'),
    );
  });

  it('ignores code and comments in index.html', () => {
    const html = '<script>const a = "x > y";</script><style>b{}</style><!-- note -->';
    expect(plugin(locales).transform(html)).toBe(html);
  });

  it("leaves other HTML pages, such as Storybook's iframe.html, as they are", () => {
    const html = '<title>Storybook</title><div>{__VITEST_INJECTOR__}</div>';
    expect(plugin(locales).transform(html, '/iframe.html')).toBe(html);
  });

  it.each([
    ['an unknown locale key', '<title>{{t:meta.missing}}</title>'],
    ['an unknown value', '<meta content="{{missing}}" />'],
  ])('rejects index.html with %s', (_case, html) => {
    expect(() => plugin(locales).transform(html)).toThrow(Error);
  });

  it('starts when every locale is complete', () => {
    expect(plugin(locales).buildStart).not.toThrow();
  });

  it('stops the build naming the file and key of every locale problem', () => {
    const blankEn = { ...en, page: { ...en.page, heading: ' ' } };
    const brokenGa = { ...ga, page: { welcome: 'Fáilte, {{ainm}}', extra: 'x' } };
    expect(plugin(new LocaleSet({ en: blankEn, ga: brokenGa }, 'en')).buildStart).toThrow(
      [
        'Locale problems:',
        'en.json: page.heading is blank',
        'ga.json: page.heading is missing',
        'ga.json: page.extra is not in en.json',
        'ga.json: page.welcome has different placeholders from en.json',
      ].join('\n'),
    );
  });
});

describe('sitemapPlugin', () => {
  async function buildSitemap(
    pagePaths: string[],
    siteUrl = 'https://example.com',
  ): Promise<string> {
    const output = (await build({
      configFile: false,
      logLevel: 'silent',
      build: { write: false, rolldownOptions: { input: 'virtual:entry' } },
      plugins: [
        {
          name: 'virtual-entry',
          resolveId: (id: string) => (id === 'virtual:entry' ? id : null),
          load: (id: string) => (id === 'virtual:entry' ? 'export {}' : null),
        },
        sitemapPlugin({ locales, siteUrl, pagePaths }),
      ],
    })) as Rolldown.RolldownOutput;
    const file = output.output.find(({ fileName }) => fileName === 'sitemap.xml');
    return file?.type === 'asset' ? Buffer.from(file.source).toString() : '';
  }

  it('lists every page in every language', async () => {
    const sitemap = await buildSitemap(['', '/about']);
    expect([...sitemap.matchAll(/<loc>(.*?)<\/loc>/g)].map(([, url]) => url)).toEqual([
      'https://example.com/en',
      'https://example.com/ga',
      'https://example.com/en/about',
      'https://example.com/ga/about',
    ]);
  });

  it('keeps the path of a site that is not at its domain root', async () => {
    expect(await buildSitemap([''], 'https://example.com/site')).toContain(
      '<loc>https://example.com/site/en</loc>',
    );
  });

  it.each([
    { name: 'a page path without a first slash', siteUrl: 'https://example.com', path: 'about' },
    { name: 'a site URL with a final slash', siteUrl: 'https://example.com/', path: '/about' },
  ])('refuses $name', ({ siteUrl, path }) => {
    expect(() => sitemapPlugin({ locales, siteUrl, pagePaths: [path] })).toThrow(Error);
  });

  it('links a page to its other languages, and unmatched visitors to the default one', async () => {
    const [page] = (await buildSitemap(['/about'])).split('</url>');
    expect(
      [...(page ?? '').matchAll(/hreflang="(.*?)" href="(.*?)"/g)].map(([, lang, url]) => [
        lang,
        url,
      ]),
    ).toEqual([
      ['en', 'https://example.com/en/about'],
      ['ga', 'https://example.com/ga/about'],
      ['x-default', 'https://example.com/en/about'],
    ]);
  });
});
