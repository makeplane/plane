# Project Currency Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each project has a currency a permitted member can set; its money amounts are in that currency.

**Architecture:** `Project.currency` is the source of truth. `Estimate.currency` of cost attributes is kept equal to it, so existing readers of cost figures do not change.

**Tech Stack:** Django/DRF, pytest (Docker), React, MobX, vitest, `packages/i18n`.

**Spec:** `docs/superpowers/specs/2026-12-12-project-currency-design.md`

## Global Constraints

- Currencies: `EstimateCurrency` (IRR, USD, EUR, CNY, RUB, AED), default `IRR`.
- Flag code `project_currency`, granted to every plan, catalogue row inactive; gate with `feature_gate_rejection`.
- New user-facing text says Projia; strings in every locale of `packages/i18n` (translate skill).
- Ports 3xxx only. No commit or push unless asked.

## Review Focus

1. A cost attribute in another currency sent by a stale or API client is refused, not stored.
2. Changing the currency of an archived project is refused (existing rule, keep it).
3. A project member or guest cannot change the currency (403).
4. The cached workspace estimate list shows the new currency right after a change.
5. Flag off: nothing changes the currency of a project through the project API.

---

### Task 1: Model, migrations, flag

**Files:** create `apps/api/plane/db/models/currency.py`, `db/migrations/0146_project_currency.py`, `billing/migrations/0034_register_project_currency_flag.py`; modify `db/models/project.py`, `db/models/estimate.py`, `billing/services/entitlements.py`, `billing/signals.py`; test `tests/contract/app/test_project_currency_app.py`.

**Produces:** `Project.currency`; `project_currency_rejection(workspace) -> Optional[dict]`; `PROJECT_CURRENCY_FLAG_CODE`; migration function `backfill_project_currency(apps, schema_editor)`.

- [ ] Failing tests: default is `IRR`; backfill takes the active cost attribute, else the newest, else `IRR`, and moves the other cost attributes; points attributes keep `""`.
- [ ] Implement; `EstimateCurrency` moves to `currency.py` and stays importable from `estimate.py`.
- [ ] Run the test file in `docker-compose-test.yml`; `makemigrations --check` reports no changes.

### Task 2: API writes and reads

**Files:** create `apps/api/plane/utils/project_currency.py`; modify `utils/estimate_types.py`, `app/serializers/project.py`, `app/views/project/base.py`, `app/views/estimate/base.py`, `api/serializers/estimate.py`, `api/serializers/project.py`, `app/views/estimate/module_report.py`; test as Task 1.

**Consumes:** Task 1. **Produces:** `apply_project_currency(project)`, `record_attribute_currency(estimate)`; `currency` in project list, detail and lite-list payloads; `currency` in module-report attributes.

- [ ] Failing tests: admin sets and lists a currency (create + patch); cost attributes follow; unsupported code 400; member 403; flag off 403 and unchanged; cost attribute in another currency 400; flag off records the attribute's currency; v1 cannot write it; report attributes carry it; team figures stay per currency after a change.
- [ ] Implement; `partial_update` also invalidates `/api/workspaces/:slug/estimates/`.
- [ ] Run new file plus estimate, spend, rate, accuracy, dashboard and project test files.

### Task 3: Web

**Files:** create `apps/web/components/project/currency/{dialog.tsx,field.tsx,use-project-currency.ts,dialog.test.tsx}`; modify `packages/types/src/project/projects.ts`, `components/project/card.tsx`, `components/project/form.tsx`, `components/projects/create/{attributes.tsx,utils.ts}`, `components/estimates/create/{modal.tsx,stage-one.tsx}`, `components/home/home-project-report-card.tsx` (and its service type), locale files.

**Consumes:** `IProject.currency`, flag code `project_currency`.

- [ ] Failing vitest: dialog warns and saves only a changed currency; refetches estimates.
- [ ] Implement controls; create form field hidden when the flag is off.
- [ ] i18n in all locales, `sync:check` clean; web types, lint, tests pass.

### Task 4: Verify

- [ ] Migrate the local stack, set a currency on `http://localhost:3000/test/projects/`, check a cost attribute and the home report, check the console.
