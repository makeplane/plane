# Billing Terms Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Execution: native, inline.

**Goal:** Sell 1, 2, 3, 6, 9 and 12 month terms with admin-set discounts, charged exactly as shown.

**Architecture:** `months` and `term_discount_percent` sit on Invoice and Subscription next to the existing `cycle`. A `BillingTerm` table holds the percentages; a service falls back to the defaults when a row is missing.

**Tech Stack:** Django/DRF (`apps/api/plane/billing`), React Router (`apps/web`, `apps/admin`), pytest in docker, vitest.

**Spec:** docs/superpowers/specs/2026-12-23-billing-terms-design.md

## Global Constraints

- Terms `(1, 2, 3, 6, 9, 12)`; defaults `{1: 0, 2: 0, 3: 5, 6: 10, 9: 15, 12: 20}`; 1 month is always 0; others 0..90.
- Month = 31 days, 12 months = 365 days.
- Gate by plan through an entitlements helper, never `plan.code`; test the off case.
- Customer-facing text says "Projia"; prices are computed by the server only.
- No commits until the user asks.

## Review Focus

- A percentage changed by the admin between the quote and the gateway callback: the paid invoice's numbers win.
- Seats added on a 6 month period: priced at that period's percentage, not 1 month's.
- A subscription bought yearly before this change: renews at its yearly price.
- The flag turned off while someone holds a multi month term: the renewal invoice is one month.
- A stored cart from before this change: dropped, not ordered with a guessed term.

### Task 1: Terms, percentages and pricing

**Files:** `models.py`, `migrations/0051_billing_terms.py`, `migrations/0052_register_multi_month_billing_flag.py`, `services/terms.py`, `services/entitlements.py`, `signals.py`, `services/public_pricing.py`; test `tests/test_billing_terms.py`.

**Interfaces (produces):**

- `terms.TERM_MONTHS`, `terms.term_discounts() -> dict[int, int]`, `terms.discount_for(months: int) -> int`, `terms.terms_for_plan(plan) -> list[dict]` (`{"months", "discount_percent"}`), `terms.offered_months(plan) -> list[int]`, `terms.set_discounts(values: dict[int, int]) -> None`
- `Plan.gross_subtotal(seats, cycle, months=1) -> int`, `Plan.calculate_subtotal(seats, cycle, months=1, discount_percent=0) -> int`
- `models.term_discount_toman(gross: int, percent: int) -> int`
- `entitlements.plan_has_feature(plan, code: str) -> bool`
- [ ] Tests (red, then green): defaults without rows; a saved row wins; 1 month stays 0; 3 seats at 1,000,000 give 4,000,000 / 8,000,000 / 11,400,000 / 21,600,000 / 30,600,000 / 38,400,000; flag off leaves `[1]`.

### Task 2: Quote, order, activation, renewal

**Files:** `services/upgrade.py`, `services/payment.py`, `services/renewal.py`, `api/views/user_views.py`, `api/serializers.py`, `api/views/admin_views.py` (MRR); test `tests/test_billing_terms.py`.

**Interfaces:**

- `cycle_length(cycle: str, months: int = 1) -> timedelta`
- `quote_for_workspace(..., months: int = 1)`; `UpgradeQuote.months`, `UpgradeQuote.discount_percent`
- `create_payment_order(..., months: int = 1)`, `issue_invoice(..., months: int = 1)`
- Quote payload adds `months`, `discount_percent`, `gross_total_toman`, `term_discount_toman`
- [ ] Tests: quote and invoice for 6 months agree; activation lasts 186 days and stores the term; seat add-on on a 6 month period uses its percentage; renewal repeats the term at the current percentage and falls back to 1 month with the flag off; a yearly subscription still renews yearly; MRR is discounted; `cycle=yearly` and `months=5` answer 400.

### Task 3: Admin and catalogue APIs

**Files:** `api/views/admin_views.py`, `api/urls.py`, `api/serializers.py`; test `tests/test_billing_terms.py`.

**Interfaces:** `GET|PATCH /api/billing/admin/terms/` with `{"terms": [{"months", "discount_percent"}]}`; `PublicPlanSerializer.terms`; entitlement gains `subscription_months`.

- [ ] Tests: only an instance admin; 91, a 1 month discount and month 5 are refused; the catalogue shows the new percentage after a PATCH.

### Task 4: Web pricing, checkout and cart

**Files:** `packages/types/src/billing`, `packages/services/src/billing`, `apps/web/helpers/{billing-pricing,pricing-cart}.ts`, `components/pricing/*`, `app/(all)/billing/page.tsx`.

**Interfaces:** `TPricingCart = {planCode, seats, months}`; `TPlanTerm = {months, discount_percent}`.

- [ ] Tests: the selector lists the plan's terms with their percentages; the quote is asked with `months`; the cart keeps it; checkout orders it; a cart without `months` is dropped.

### Task 5: Admin panel

**Files:** `apps/admin/app/(all)/(dashboard)/billing/plans/`, `packages/services` billing admin methods.

- [ ] Test: the card shows the six terms, 1 month read-only, and saves the others.

### Task 6: Verification

- [ ] Billing pytest, makemigrations check, ruff; type check, web and admin vitest, oxlint; browser check of `/pricing`, `/billing` and the admin card without paying.
