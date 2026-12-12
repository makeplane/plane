# Company Dashboard Widgets Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add four widgets to the company dashboard: modules at risk, created against delivered per week, age of
overdue work, planning health.

**Architecture:** The existing `GET /api/users/me/company-dashboard/` response grows; the access rule is untouched
(everything reads from the workspaces `company_dashboard_scope` returns). The module verdict is a pure function.
The web adds cards to the existing page.

**Tech Stack:** Django/DRF, pytest in Docker; React Router web app, SWR, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-10-company-dashboard-widgets-design.md` (and the dashboard spec it extends).

## Global Constraints

- No new flag (`company_dashboard`), no new tables, no new filters, no money, no work item names.
- "Today" is each project's day. Drafts, triage and deleted items are never counted.
- Age buckets in days past due: 1-7, 8-30, more than 30; their sum equals the Overdue tile.
- Pace window 30 days, or days since the module's start date when shorter; no pace verdict for a future start or a
  start fewer than 7 days ago. "Nothing delivered" needs 30 or fewer days left. At most 10 modules are returned.
- Queries do not grow with members or work items; per-project queries only for module scope and estimates.
- Text in all 24 locales in `packages/i18n/src/locales` and `packages/i18n/locales`, then `pnpm --filter @plane/i18n build`.
- No commits: the repo commits only when the developer asks.
- API tests, from the repo root:
  `docker compose -f docker-compose-test.yml run --rm api-tests pytest <paths> -q -n 1 -p no:cacheprovider`
- Web, from `apps/web`: `npx vitest run`, `npx tsc --noEmit`; from the root: `npx oxfmt <files>`,
  `npx oxlint --deny-warnings <files>`.

## Review Focus

- A module due today is not late; it has one day left.
- An open work item whose only assignee was removed counts as having no assignee.
- Age buckets follow the project's timezone, and their edges (7/8, 30/31) land on the right side.
- Modules of an archived project, an archived module, or a project with modules turned off never appear.
- A workspace with no projects or no modules gives zeros and "nothing can be judged", not an error.

---

### Task 1: Server — created per week, overdue age, planning health

**Files:**

- Modify: `apps/api/plane/utils/company_dashboard.py`
- Test: `apps/api/plane/tests/contract/app/test_company_dashboard_app.py`

**Interfaces (Produces), added to the response:**

- `trend[i].created: int` beside `delivered`
- `overdue_age: {"week": int, "month": int, "older": int}`
- `planning: {"open": int, "without_assignee": int, "without_due_date": int, "estimable": int, "without_estimate": int}`

- [ ] **Step 1: Write the failing tests**
  - `test_created_per_week`: items created today, 8 days ago (via `update(created_at=...)`), one cancelled, one
    draft, one archived: `[w["created"] for w in data["trend"]][-2:] == [1, 2]` (the archived one counts; cancelled
    and draft do not).
  - `test_overdue_age_edges`: open items due 1, 7, 8, 30 and 31 days ago, one due today, one completed and late:
    `data["overdue_age"] == {"week": 2, "month": 2, "older": 1}` and the sum equals `data["summary"]["overdue"]`.
  - `test_planning_health`: with a primary points estimate, four open items — one with assignee, due date and
    estimate; one bare; one with a removed assignee (`deleted_at` set); one without a state — and one completed
    bare item: `planning == {"open": 4, "without_assignee": 3, "without_due_date": 3, "estimable": 4,
"without_estimate": 3}`.
  - `test_planning_without_an_estimate_attribute`: `estimable == 0`, `without_estimate == 0`.
  - `test_planning_leaves_out_rolled_up_parents`: time estimate with rollup on, a parent and one sub-item:
    `estimable == 1`.

- [ ] **Step 2: Run the test file.** Expected: the five new tests fail with `KeyError`.
- [ ] **Step 3: Implement.** Extend the annotations of `_current_figures` (age buckets, `Q(~Exists(...))` for the
      assignee, due date). Estimates: per project with a live primary estimate, open ids minus
      `rolled_up_parent_ids`, comparing `estimate_point__estimate_id`. Created: `_created_items(zones, todays, days, now)`
      over `Issue.objects`, excluding drafts, `cancelled` and `triage`; `_trend(delivered, created, days, today)`.
- [ ] **Step 4: Run the test file.** Expected: all pass.

### Task 2: Server — modules at risk

**Files:**

- Create: `apps/api/plane/utils/company_modules.py`
- Modify: `apps/api/plane/utils/company_dashboard.py` (call it, add `modules` to the response)
- Test: `apps/api/plane/tests/unit/utils/test_company_modules.py`, and the contract file above

**Interfaces:**

- `module_verdict(open_count: int, completed_ages: list[int], target: date, start: date | None, today: date)
-> tuple[str, int] | None` — `("late", days late)`, `("over_pace", days over)`,
  `("nothing_delivered", window days)`.
- `modules_at_risk(projects: list, todays: dict, zones: dict, joined: set) -> dict` returning
  `{"items": [...], "total": int, "dated": int, "undated": int}`; each item
  `{id, name, project_id, project_name, workspace_slug, is_member, target_date, open, verdict, days}`.

- [ ] **Step 1: Write the failing unit tests** (`today = date(2026, 12, 10)`):
  - due yesterday, 3 open → `("late", 1)`
  - due today, 1 open, 30 deliveries → `None`
  - due 22 Dec (13 days left), 14 open, 10 ages inside 30 → `("over_pace", 29)` (needs 42 days)
  - exactly on pace (13 open, 30 deliveries, 13 days left) → `None`
  - no delivery, 30 days left → `("nothing_delivered", 30)`; 31 days left → `None`
  - start 10 days ago, 20 days left, 10 open, 5 ages under 10 and 20 ages of 15 → `None` (window 10, needs 20)
  - start 6 days ago, or in the future, nothing delivered, 5 days left → `None`; same but due yesterday → late
  - 0 open and due last month → `None`

- [ ] **Step 2: Run.** Expected: import error.
- [ ] **Step 3: Implement `module_verdict`.** `days_left = (target - today).days + 1`; window
      `min(30, (today - start).days)` or 30; over pace when `open * window > delivered * days_left`, days over
      `ceil(open * window / delivered) - days_left`.
- [ ] **Step 4: Run.** Expected: pass.
- [ ] **Step 5: Write the failing contract tests:**
  - an epic whose only items are in a child feature is returned with `open` counting them, and both rows appear
    when both are late
  - archived module, completed module, cancelled module, `module_view=False` project, archived project: none appear
  - paused late module appears; `undated` counts open modules without a due date, `dated` those with one
  - order: late (most days first), then over pace, then nothing delivered; 12 risky modules give 10 items and
    `total == 12`
  - `is_member` false for a project not joined; a module of a workspace the viewer does not administer is absent
  - no modules: `{"items": [], "total": 0, "dated": 0, "undated": 0}`

- [ ] **Step 6: Run.** Expected: `KeyError: 'modules'`.
- [ ] **Step 7: Implement `modules_at_risk`** with `module_scope` per project that has dated open modules.
- [ ] **Step 8: Run** both test files plus `tests/contract/app/test_module_rollup_app.py`, then `ruff check` and
      `ruff format --check` on the touched files. Expected: all pass, clean.

### Task 3: Web — the four cards

**Files:**

- Modify: `apps/web/components/company-dashboard/service.ts`, `view.tsx`, `view.test.tsx`, `root.test.tsx` (fixtures)
- Create: `apps/web/components/company-dashboard/flow-chart.tsx`, `modules-at-risk.tsx`, `health.tsx`
- Modify: `company_dashboard` keys of `project.json` in all locales

**Interfaces:** types in `service.ts` mirror Tasks 1 and 2. Components: `FlowChart({ trend })`,
`ModulesAtRisk({ modules })`, `OverdueAge({ age })`, `PlanningHealth({ planning })`.

Text keys (label-and-number wording, so no language needs plural forms): `flow_title`, `created`, `flow_grew`,
`flow_shrank`, `flow_unchanged` (`{count}`), `risk_title`, `risk_module`, `risk_due`, `risk_why`, `risk_late`,
`risk_over_pace`, `risk_nothing` (`{days}`), `risk_none`, `risk_no_dates`, `risk_undated` (`{count}`), `risk_more`
(`{shown}`, `{total}`), `age_title`, `age_week`, `age_month`, `age_older`, `planning_title`, `planning_assignee`,
`planning_due`, `planning_estimate`, `as_of_now`.

Layout order: tiles, flow chart, modules at risk, overdue age and planning health side by side (stacked on narrow
screens), projects, members. The three "now" cards show `as_of_now`.

Chart: created `STATE_CHART_COLORS.unstarted`, delivered `STATE_CHART_COLORS.completed`, created always first in a
pair, a legend; check the pair with the dataviz `validate_palette.js` in light and dark. Values show above the bars
when there are 6 weeks or fewer; always readable by screen readers through hidden text.

- [ ] **Step 1: Write the failing tests** in `view.test.tsx`:
  - legend names both series; a week's hidden text contains both counts; the line reads `flow_grew:3`,
    `flow_shrank:2` or `flow_unchanged` from the sums
  - risk table shows each verdict's sentence; the module name links to
    `/acme/projects/p1/modules/m1/` only when `is_member`
  - `risk_none` with `dated > 0`, `risk_no_dates` with `dated == 0`, `risk_undated:3`, `risk_more:10/12`
  - age card shows the three counts; planning shows `percent_of:60/42`-style text and a dash when the total is 0

- [ ] **Step 2: Run** `npx vitest run components/company-dashboard`. Expected: the new tests fail.
- [ ] **Step 3: Implement** the components, types and keys.
- [ ] **Step 4: Run** the whole web suite, `tsc`, `oxlint`. Expected: all pass, 0 warnings.

### Task 4: Browser check

- [ ] **Step 1:** Rebuild `@plane/i18n`; if the page serves stale text, restart the `web` preview server.
- [ ] **Step 2:** `localhost:3000/test/dashboard/` on real data: overdue age sums to the tile; the planning counts
      match a database count.
- [ ] **Step 3:** Mocked responses (page only) for the filled state at desktop, 375px and RTL: no horizontal page
      scroll, no new console errors. Reload to drop the mock and reset the viewport.
