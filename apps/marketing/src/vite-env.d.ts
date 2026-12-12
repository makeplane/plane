/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Absolute URL that receives the waitlist POST. Empty means "not connected". */
  readonly VITE_WAITLIST_ENDPOINT?: string;
  /** Locale code used at build time, e.g. "en". */
  readonly VITE_LOCALE?: string;
  /** Public site origin, used for the canonical URL. */
  readonly VITE_SITE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
