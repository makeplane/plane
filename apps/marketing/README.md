# Projia — marketing site

The public landing page for **Projia**, a work-management platform for any team.
This is a static site: one HTML page, one small client script, no backend.

## Run, build, deploy

```bash
pnpm --filter marketing dev        # http://127.0.0.1:3003
pnpm --filter marketing build      # writes apps/marketing/dist
pnpm --filter marketing preview    # serves the built site on 127.0.0.1:3003
```

`pnpm dev` at the repo root also starts this site, beside web (3000), admin (3001) and space (3002).

Deploy: upload `apps/marketing/dist` to any static host (Netlify, Cloudflare Pages, S3, Nginx).
The output is plain files; there is no server runtime. Point `projia.io` and `projia.ir` at the host.
Set `VITE_WAITLIST_ENDPOINT` in the build environment, then rebuild.

## Tech choice

**Plain Vite + TypeScript, no UI framework.**
The page has no client state beyond a theme switch, a menu, a form and a reveal animation.
A framework would ship a runtime the page does not use. Vite is already the bundler in this
monorepo, so the app adds no new toolchain. The HTML is rendered **at build time** from the
locale file (`src/render.ts` runs inside the Vite config), so the shipped page carries the
copy in the markup for search engines, and the client script only attaches behaviour.

## What the page argues, and why

The page was rebuilt after checking the live homepages of ClickUp, Notion, monday.com, Linear
and Asana (December 2026). The points that shaped this page:

- **Name the enemy, do not list features.** ClickUp names "work sprawl"; Asana sells a
  "human-agent operating model". Projia names its own: the weekly rebuild of status and cost
  across a board, a timesheet and a chat. It gets a full band after the hero (`#cost`).
- **Show the mechanism, not only the outcome.** Linear's copy is operational ("start, steer and
  review agent work"). Projia therefore shows four steps - scope, plan, deliver, account - with
  the mechanism and two concrete facts on each (`#thread`).
- **Answer the questions a buyer already asks.** Notion and Linear put proof of workflow detail
  above a feature grid. The comparison table (`#compare`) answers five weekly questions and
  shows what the answer takes today, without naming or attacking a competitor.
- **Segment by the customer's own shape.** monday.com leads with departments. Projia leads with
  the shapes of billable work: agency, social, architecture, engineering (`#playbooks`).
- **Refuse to fake proof.** None of those pages can be copied literally: they have customers,
  awards, ROI studies and shipped AI. Projia has none of these yet, so the page uses an honest
  status note on the roadmap and no logo wall, no statistics, no testimonial.
- **Match the ask to the stage.** A waitlist page asks for one email and says what happens next.
  The CTA states that Projia is in build and that access comes in small groups.

Section order: hero -> where the picture breaks -> the four-step thread -> comparison table ->
playbooks -> AI roadmap (all planned) -> control and trust -> waitlist -> FAQ.

## Environment

| Variable                 | Default | Meaning                                       |
| ------------------------ | ------- | --------------------------------------------- |
| `VITE_WAITLIST_ENDPOINT` | empty   | URL that receives the waitlist `POST` (JSON). |
| `VITE_LOCALE`            | `en`    | Locale rendered at build time.                |
| `VITE_SITE_URL`          | —       | Reserved for a per-environment canonical URL. |

No secrets. The endpoint is public, so it must accept anonymous `POST` requests
(for example a form endpoint or a serverless function). Copy `.env.example` to `.env` locally.

The form sends `{ email, team, source: "projia-landing", locale }`.

**Fallback:** if `VITE_WAITLIST_ENDPOINT` is empty, the form does not fake a success. It shows
a message with `hello@projia.io`. If the request fails, the same email route is offered.

## Change copy, brand or language

- **Copy:** all text is in `src/i18n/en.ts`. Edit the values; the markup follows.
- **Brand:** the name appears in `src/i18n/en.ts` (`brand.name`, `meta`, `footer`), in
  `apps/marketing/index.html` (title, Open Graph, canonical) and as the wordmark.
  - The **mark** is inline SVG in `src/render.ts` (`mark(id)`), rebuilt from the supplied logo:
    two paths and a cyan-to-violet gradient, `viewBox="0 0 590 535"`. To use the official vector,
    replace the two `<path>` values and keep the gradient.
  - The **wordmark** is type, not vector: Inter at 700 with tight tracking, in brand navy. Change
    `.wordmark-text` in `src/styles.css` to change it.
  - `public/favicon.svg` repeats the mark in white on a gradient tile. Keep it in step with the
    mark when you change it.
- **Colours and type:** all tokens are at the top of `src/styles.css`. Brand tokens are
  `--brand-cyan`, `--brand-blue` and `--brand-violet` (from the logo), plus `--ink` (navy) and
  `--accent` (the accessible action blue). Light and dark themes are two token sets. The gradient
  is used only for the mark and decorative fills, never for small text.
- **Add a language (for example Persian):**
  1. Copy `src/i18n/en.ts` to `src/i18n/fa.ts`, translate the values, set `lang: "fa"` and
     `dir: "rtl"`.
  2. Register it in `src/i18n/index.ts` (`const locales = { en, fa }`).
  3. Build per locale: `VITE_LOCALE=fa pnpm --filter marketing build`, and publish each output
     under its own path or domain.
  4. CSS uses logical properties (`inset-inline`, `padding-inline`, `border-inline-*`), so the
     layout mirrors without extra rules. Check two places in RTL: the mock-up and the status
     note border.

## Assets

`public/og.jpg` is the Open Graph card (1200×630, about 59 KB): brand mark, wordmark, headline and
`projia.io`, drawn on the brand gradient. It is a flat image, so it does not follow the copy file —
regenerate it when the headline changes, and keep it below 300 KB. `public/favicon.svg` is the
brand mark on a gradient tile.
`sitemap.xml` and `robots.txt` are static; update the URL when the domain is live.

## Accessibility and motion

- Semantic landmarks, one `h1`, labelled sections, a skip link, visible focus rings.
- Theme toggle reports state with `aria-pressed`; the menu toggle uses `aria-expanded`.
- The mock-up is `aria-hidden` and has a visible caption that says it is an illustration.
- Colour tokens target WCAG AA for body text and buttons in both themes.
- Motion (reveal, hover, smooth scroll) is turned off under `prefers-reduced-motion: reduce`.

## Assumptions

The brief left these open, so these are the choices made:

1. **AI status.** Assistant, Reviewer and Agent are all marked **Planned**. Nothing on the page
   claims a shipped AI feature. The page says so in its own words above the roadmap.
2. **No prices, dates, numbers or social proof.** The page has no pricing, no launch date, no
   statistics, no customer names, no testimonials and no partner logos. The mock-up shows hours
   and labels only, and its caption says it is an illustration.
3. **Pricing copy** says pricing is not final and that waitlist members hear first. It invents
   no amount.
4. **Contact** is `hello@projia.io`. It is a placeholder mailbox; change it in `src/i18n/en.ts`.
5. **Domains** `projia.io` and `projia.ir` appear in the footer and the canonical URL.
6. **English only now**, but the copy and layout are ready for Persian RTL.
7. **No analytics, no cookies, no third-party scripts.** The theme choice is kept in
   `localStorage` only.
8. **Waitlist storage is external.** The site needs an endpoint to keep signups; until one is
   set, it sends people to email.
9. **Port 3003**, per the repo rule to stay in the 3xxx range.
10. **License:** the app is part of this AGPL-3.0 repository; the page footer credits the
    open-source Plane platform it is built on.

## Design decisions (short)

- **Palette:** taken from the logo — cyan `#00A7FF`, blue `#0E37FD`, violet `#6A1FFE` — on cool
  paper, with navy `#0A1740` as ink and a deeper action blue that keeps white button text at
  AA contrast. The gradient is used at mark size and for large soft fills only.
- **Type:** a book serif (Iowan Old Style / Palatino / Georgia stack) for headings, Inter for
  text and for the wordmark. The serif gives the page an editorial voice that sets it apart from
  the geometric sans of the logo, and needs no display web font.
- **Layout:** one wide column, strong section rhythm, alternating paper tones. Sections alternate
  left-aligned headings with a max line length, and cards only where the content is a set.
- **Product visual:** the workspace mock is built from HTML, CSS and inline SVG: rail, board
  columns, planned-vs-actual bars, capacity meter. It downsizes by dropping the rail and the
  third column, never by shrinking text below legibility.
- **Honesty as a design element:** the AI roadmap uses a neutral status pill and a visible note.
  Planned phases are visibly planned, in the same place a reader would expect a "new" badge.

## Changelist

### Competitive rewrite

Changed:

- `src/i18n/en.ts` — new copy throughout. New position ("the plan, the hours and the cost live
  on the same item"), new sections (`cost`, `thread`, `compare`, `playbooks`), concrete examples
  in each AI phase, an extra FAQ entry that says Projia is not an accounting system.
  `capabilities` and `teams` were removed; their content moved into the four steps and the
  playbooks.
- `src/render.ts` — new section order and new blocks: statement band, numbered step rows with a
  mechanism panel, a semantic `<table>` comparison with `data-label` for the mobile layout, a
  playbook list, and a rule list for governance. Also fixed a duplicate `id` on the FAQ heading.
- `src/styles.css` — new components (`.section-band`, `.step`, `.compare-table`, `.playbook`,
  `.rule`); the old card grids were removed. Added `--on-ink` tokens so the navy band and the
  call-to-action keep readable text in **both** themes; the dark theme was unreadable there
  before. The comparison table stacks into labelled rows below 760px.
- `public/og.jpg` — new 1200×630 card with the new headline (gradient, brand mark, subline,
  `projia.io`).
- `index.html` — Open Graph image alt text.
- `README.md` — this benchmark section.

#### دلیل تغییرات (برای PO)

نسخهٔ قبلی از یک الگوی تکراری ساخته شده بود: پنج بخش پشت سر هم با یک ساختار یکسان (تیتر + کارت‌های هم‌اندازه).
صفحهٔ رقبای اصلی (ClickUp، Notion، monday، Linear، Asana) بررسی شد و صفحه بر اساس سه درسی که از آن‌ها گرفته شد بازنویسی شد:
نام‌بردن از مشکل واقعی به‌جای فهرست قابلیت، نشان‌دادن سازوکار کار به‌جای ادعای نتیجه، و پاسخ به سؤال‌هایی که مشتری همین حالا می‌پرسد.
همچنین یک باگ واقعی رفع شد: در تم تیره متن روی نوار سرمه‌ای و بخش ثبت‌نام خوانا نبود.
هیچ آمار، قیمت، نام مشتری یا قابلیت عرضه‌نشده‌ای اضافه نشد؛ سه فاز هوش مصنوعی همچنان «برنامه‌ریزی‌شده» علامت خورده‌اند.

### Brand update (logo and colours)

Changed:

- `src/render.ts` — new brand mark as inline SVG (two paths, unique gradient id per instance),
  replacing the placeholder hexagonal mark. Header and footer wordmark now use it.
- `src/styles.css` — palette replaced with the brand colours: cyan, blue, violet and navy. Cool
  paper and surface tones, new action blue, new tag and icon tints, gradient meter and bars,
  brand-cyan eyebrow on the dark call-to-action, blue focus ring. Both themes updated.
- `public/favicon.svg` — brand mark in white on the gradient tile.
- `public/og.jpg` — new 1200×630 card with the mark, wordmark, headline and `projia.io`.
- `index.html` — theme colours and Open Graph image path and size.
- `README.md` — brand, asset and palette notes.

Removed: the warm paper, pine and clay tokens, and the placeholder favicon shape.

#### دلیل تغییرات (برای PO)

لوگو و رنگ‌بندی برند روی صفحه اعمال شد: نشان برند به‌صورت وکتور، و پالت آبی‑بنفش با متن سرمه‌ای.
هدف این است که صفحه با هویت بصری محصول یکی باشد، در هر دو تم روشن و تیره خوانا بماند و در اندازه‌های کوچک هم درست دیده شود.

### Initial page

Added:

- `apps/marketing/` — new static app: `index.html`, `vite.config.ts` (build-time page render),
  `src/i18n/en.ts` (all copy), `src/render.ts` (markup + inline SVG), `src/main.ts` (theme, menu,
  waitlist validation and submit, reveal), `src/styles.css` (design tokens, both themes, RTL-safe
  layout, breakpoints from 360px up).
- `public/` — `favicon.svg`, `og.jpg`, `robots.txt`, `sitemap.xml`.
- `README.md` — run/build/deploy, assumptions, copy and language workflow, design notes.

Changed: nothing outside `apps/marketing/`. The workspace picks the app up through `apps/*`.

### دلیل تغییرات (برای PO)

یک صفحهٔ معرفی (لندینگ) برای پروژیا ساخته شد تا پیش از عرضه، محصول معرفی شود و لیست انتظار جمع شود.
همهٔ متن‌ها در یک فایل زبان هستند تا بعداً فارسی و راست‌به‌چپ بدون تغییر طراحی اضافه شود.
قابلیت‌های هوش مصنوعی صادقانه «برنامه‌ریزی‌شده» علامت خورده‌اند، هیچ قیمت و آماری ساخته نشده، و فرم لیست انتظار تا وقتی سرویس واقعی وصل نشود، وانمود نمی‌کند ثبت انجام شده است.
