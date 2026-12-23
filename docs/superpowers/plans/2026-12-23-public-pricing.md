# Public pricing page and cart: implementation plan

**Spec:** `docs/superpowers/specs/2026-12-23-public-pricing-design.md`
**Execution:** native, inline. Branch `feat/public-pricing` from `local-dev`. TDD per task.

## Global constraints

- "Projia" in new user-facing text; Persian, right to left, like `/billing`.
- Ports 3xxx only. No new dependency.
- Gate with the `public_pricing` flag; never branch on `plan.code`.

## Review focus

- A visitor must never get another workspace's data: `workspace_slug` on the public quote is ignored.
- A cart naming a plan that no longer exists, or a seat count outside the plan's range, or yearly on a
  monthly-only plan, must not break the page or checkout.
- Broken or hand-edited cart JSON in the browser is treated as no cart.
- Flag off: page and endpoints say "not available", with no plan data.
- Zero active plans: the page says so instead of rendering an empty grid.

## Task 1: public API

**Files:** `billing/services/public_pricing.py` (new), `billing/api/views/public_views.py` (new),
`billing/api/views/user_views.py` (share quote parsing), `billing/api/urls.py`,
`billing/migrations/0050_register_public_pricing_flag.py`, `billing/signals.py`,
`utils/constants.py`, test `billing/tests/test_public_pricing.py`.

**Produces:**
`GET /api/billing/public/pricing/` → `{plans: PublicPlan[], comparison: Row[]}` where
`Row = {code, name, description, category, unit_label, values: {[plan_code]: {enabled, limit}}}`.
`GET /api/billing/public/pricing/<code>/quote/?seats&cycle` → same shape as the signed-in quote.
Both 404 when the flag's default is off.

## Task 2: types and service

`packages/types/src/billing` (`TPublicPricing`, `TPlanComparisonRow`), `packages/services/src/billing`
(`publicPricing()`, `publicPlanQuote(code, {cycle, seats})`, SWR keys).

## Task 3: cart helper

`apps/web/helpers/pricing-cart.ts`: `readCart()`, `saveCart(item)`, `clearCart()`,
`fitCart(item, plans)` → item clamped to the plan's range and offered cycle, or null. Test first.

## Task 4: `/pricing` page

`apps/web/app/(all)/pricing/{layout,page}.tsx`, `components/pricing/*`, route in `routes/core.ts`,
`pricing` in `RESTRICTED_URLS`. Component test: plans, comparison order, quote, add to cart, flag off.

## Task 5: carry the cart to checkout

`components/pricing/cart-banner.tsx` in `components/workspace/content-wrapper.tsx`; `/billing`
preselects from the cart and clears it after the order is created; link in
`components/auth-screens/header.tsx`. Component tests.

## Task 6: verify

Billing tests, web tests, type check, lint; browser: signed-out `/pricing`, add to cart, banner,
prefilled checkout (no payment is made).
