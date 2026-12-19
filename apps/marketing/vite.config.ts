import { defineConfig, type Plugin } from "vite";
import { defaultLocale, getDict, type Locale } from "./src/i18n/index.ts";
import { render } from "./src/render.ts";

/**
 * Renders the page shell at build time (and in dev) from the locale file, so the
 * shipped HTML carries the copy and needs no client-side templating. The client
 * bundle only adds behaviour: theme, navigation, waitlist form, reveal animation.
 */
function pagePlugin(locale: Locale): Plugin {
  return {
    name: "projia-page",
    transformIndexHtml: {
      order: "pre",
      handler(html) {
        const dict = getDict(locale);
        const page = render(dict);

        return html
          .replace('<html lang="en" dir="ltr"', `<html lang="${page.lang}" dir="${page.dir}"`)
          .replace(/<!--META_TITLE-->/g, page.title)
          .replace(/<!--META_DESCRIPTION-->/g, page.description)
          .replace(/<!--META_JSONLD-->/g, page.jsonLd)
          .replace("<!--APP_HTML-->", page.html);
      },
    },
  };
}

const locale = (process.env.VITE_LOCALE as Locale | undefined) ?? defaultLocale;

export default defineConfig({
  plugins: [pagePlugin(locale)],
  server: {
    host: "127.0.0.1",
    port: 3003,
    strictPort: true,
  },
  preview: {
    host: "127.0.0.1",
    port: 3003,
    strictPort: true,
  },
  build: {
    target: "es2022",
    cssMinify: true,
  },
});
