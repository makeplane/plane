import { en } from "./en.ts";

export type Dict = typeof en;
export type Locale = keyof typeof locales;

const locales = { en } as const;

export const defaultLocale: Locale = "en";

export function getDict(locale: string | undefined): Dict {
  if (locale && locale in locales) {
    return locales[locale as Locale];
  }
  return locales[defaultLocale];
}
