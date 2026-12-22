# Admin panel bilingual EN/FA — design

**Date:** 2026-12-23
**Scope:** `apps/admin` only (god-mode panel)

## Intent

Admins read the panel in English or Persian. Today the billing and access-policy screens are Persian-only, so an English-speaking operator cannot use them. The panel gets one language switch. The choice is remembered in the browser.

## Goals

- One EN/FA switch, visible on every admin page, in the sidebar footer.
- Default language stays Persian, so the current Persian screens do not change on first load.
- Billing pages and the access-policy page are fully translated (labels, headings, empty states, buttons, toasts, filters, column headers, CSV header row).
- Direction follows the language: RTL for FA, LTR for EN. Dates and numbers use `fa-IR` for FA and `en-US` for EN.
- Pages that are already English (General, Email, Authentication, Workspace, AI, Image) stay as they are.

## Non-goals

- No change to `packages/i18n` or the web app. Its 18 locales keep their own sync rules and would all have to change for admin-only strings.
- No server-side saving of the language. The setting is per browser.
- Data from the API (names, emails, error text from the server) is shown as the server sends it.

## Anti-goals

- A Persian screen that changes its wording or layout in FA mode.
- A switch that resets other admin state (filters, pagination) when toggled.

## Approaches (considered)

1. **Browser-stored switch with an admin-local dictionary (chosen).** Keys live in `apps/admin/i18n/`. Small change, no API work, no effect on other apps.
2. Account-stored switch (new field on the instance admin, migration, API). Same on every device, but adds backend work for a UI preference.
3. Shared keys in `packages/i18n`. Consistent with the rest of the product, but every key has to appear in all 18 locales or `sync-check` fails, for strings only the admin panel uses.

## Design

- **Store:** `apps/admin/lib/admin-language.ts`. Key `projia-admin-language`, values `"fa" | "en"`, default `"fa"`. Reads and writes are wrapped so a blocked `localStorage` falls back to the default. An invalid stored value falls back to the default.
- **Dictionary:** `apps/admin/i18n/admin-messages.ts`. A typed object `{ fa: {...}, en: {...} }` with the same keys. Missing EN keys fall back to FA.
- **Hook:** `useAdminLanguage()` returns `{ language, setLanguage, t, dir, locale }`. It subscribes to changes across components through a small event on the window, so the sidebar switch updates pages already on screen.
- **Document:** a provider keeps `<html lang>` and `dir` in sync with the language.
- **Switch:** a segmented control in the sidebar footer labelled "EN / FA" in both languages.
- **Frame:** `BillingRTLFrame` takes its `dir` from the language instead of always using `rtl`.
- **Constants:** constant arrays of labels become functions or are read at render time, so they follow the language.

## Verification

- Vitest unit tests (added to `apps/admin` as devDependencies from the workspace catalog) for: the store (default, invalid value, blocked storage), `t` (fallback to FA, interpolation), `dir`/`locale`, and the formatters (`fa-IR` vs `en-US`).
- Browser check on `http://localhost:3001/god-mode/` in both languages, including the billing and access-policy pages, the sidebar switch, and that FA output matches the previous screens.
- `oxlint`, `oxfmt --check`, and `react-router typegen && tsc --noEmit` for `apps/admin`.

## Changelist (summary)

- Added: language store, dictionary, hook, provider, sidebar switch, admin Vitest setup.
- Changed: billing and access-policy pages and the billing layout, constants, and formatters use the dictionary.
- Fixed earlier this session: the access-log hook-order crash.
- Not changed: packages/i18n, web app, API.

## Calls I made (not asked)

- Default language is FA, so the existing Persian admin is the starting point.
- Switch sits in the sidebar footer, so it is on every admin page.
- Tests use Vitest from the catalog, the same versions the web app uses.
