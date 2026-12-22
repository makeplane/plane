# Company dashboard management reports Implementation Plan

> **For agentic workers:** executed inline in this session (executing-plans). Steps use checkbox (`- [ ]`) syntax.

**Goal:** Rebuild the company dashboard as three tabs (Tasks, Cost, People) with the new cost and capacity figures.

**Architecture:** One endpoint keeps returning the whole report. New figures are computed in `plane/utils/company_dashboard.py` next to the existing ones, gated by two new flags. The web page renders the existing sections under Tasks and adds Cost and People.

**Tech Stack:** Django/DRF, pytest (Kiri test stack), React, SWR, Propel, vitest, `@plane/i18n`.

**Spec:** `docs/superpowers/specs/2026-12-20-company-dashboard-management-design.md`

## Global Constraints

- New user-facing text is in Projia's voice and goes into all 24 locales in both folders (`packages/i18n/locales` and `packages/i18n/src/locales`).
- Each new capability has a FeatureFlag in `apps/api/plane/billing`, enabled on every plan.
- Never add amounts of different currencies together.
- Rates and costs of a person only for `visible_rate_member_ids`.
- Ports: only 3xxx (web 3000, API 3010).

## Task 1: Cost and capacity figures (backend)

**Files:**

- Modify: `apps/api/plane/utils/company_dashboard.py`
- Test: `apps/api/plane/tests/contract/app/test_company_dashboard_app.py` (new cases at the end)

**Interfaces:**

- Produces: `build_company_dashboard(user, workspaces, days, now)` returns the existing keys plus `cost` and `columns.cost`, `columns.capacity`, and per member `allocated_percent`, `capacity_hours`, `utilization_percent`, `open`, `cost`.
- Consumes: `auto_cost_spend`, `estimate_readings`, `visible_rate_member_ids`, `can_see_auto_cost` (existing).

- [ ] **Step 1: Write failing tests** for: budget of a cost-estimate project = sum of primary values; actual = priced worklog × rate in the project currency; unpriced seconds counted; totals split by currency; capacity hours and utilization for a person with 50% allocation over 30 days; cost of a person hidden when not visible.
- [ ] **Step 2: Run them, expect FAIL** (`kiri compose ... run --rm api-tests pytest plane/tests/contract/app/test_company_dashboard_app.py -k cost_or_capacity`).
- [ ] **Step 3: Implement** `_cost_figures(user, workspaces, projects, zones, days, now)` and `_capacity_figures(...)`; add `CAPACITY_HOURS_PER_DAY = 8`, `CAPACITY_WORKDAYS_PER_WEEK = 5`, `CAPACITY_DAYS_PER_WEEK = 7`.
- [ ] **Step 4: Run the tests, expect PASS**, then the whole company dashboard file.

## Task 2: Feature flags and gating

**Files:**

- Create: `apps/api/plane/billing/migrations/0040_register_company_dashboard_cost_flags.py` (registers `company_dashboard_cost` and `company_dashboard_capacity`, inactive row, enabled on all plans)
- Modify: `apps/api/plane/billing/services/entitlements.py` (constants and `company_dashboard_cost_rejection`, `company_dashboard_capacity_rejection`)
- Modify: `apps/api/plane/utils/company_dashboard.py` (use the rejections to fill `cost` and `columns`)
- Test: `apps/api/plane/tests/contract/app/test_company_dashboard_app.py` (off case for each flag)

- [ ] **Step 1: Failing tests**: with the flag refused, `cost` is null and the column is absent; with it allowed, the figures are present.
- [ ] **Step 2: FAIL**, then implement, then **PASS**.

## Task 3: Web service types and tab shell

**Files:**

- Modify: `apps/web/components/company-dashboard/service.ts` (types for `cost`, the new member fields, `columns`)
- Modify: `apps/web/components/company-dashboard/view.tsx` (tabs: Tasks, Cost, People; summary cards above)
- Create: `apps/web/components/company-dashboard/cost-panel.tsx`
- Create: `apps/web/components/company-dashboard/people-panel.tsx`
- Create: `apps/web/components/company-dashboard/capacity.ts` (pure helpers: utilization band, format money per currency)
- Test: `apps/web/components/company-dashboard/capacity.test.ts`, `view.test.tsx` (tab switching, cost tab hidden when `cost` is null)

- [ ] **Step 1: Failing tests** for the helpers and tab visibility.
- [ ] **Step 2: FAIL**, implement, **PASS**.

## Task 4: Translations

**Files:** `packages/i18n/{locales,src/locales}/<24 locales>/*.json` (keys under `company_dashboard`), then `pnpm turbo run build --filter=@plane/i18n`.

- [ ] Add keys: tab labels, cost titles and columns, people columns, capacity note, "not set", "hidden"/"unpriced" notes.

## Task 5: Checks and browser verification

- [ ] `pytest` on the company dashboard file, `ruff check` and `ruff format --check` on changed Python.
- [ ] `tsc --noEmit`, `oxlint --deny-warnings`, `oxfmt --check`, `vitest run` on changed web folders.
- [ ] Browser: `http://localhost:3000/test/dashboard/` with each tab, 30 and 90 days.

## Task 6: Changelist and PO rationale

- [ ] Changelist (added, changed, removed) and a short Persian "دلیل (خواستهٔ PO)" in the final message.
