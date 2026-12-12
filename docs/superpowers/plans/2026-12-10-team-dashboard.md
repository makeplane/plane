# Team dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A Teams-hub page that shows each team's and member's work over a chosen date range.

**Architecture:** One read-only endpoint computes per-item facts once and sums them per member and per team (a
team is the union of its members' items). The web page asks for one range and switches between five views on
the same answer.

**Tech Stack:** Django/DRF, React Router, SWR, `@plane/blocks` DateRangeSelect, `@plane/i18n`, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-10-team-dashboard-design.md`

## Global Constraints

- Workspace admins only; flags `teams` and `team_dashboard` must both allow. New flag: boolean, every plan.
- No score or ranking. No new tables. A shared item counts once in a team's figures.
- Range: both ends included, project-local calendar days, at most 366 days, default the last 30 days.
- Estimated and spent are summed over the delivered items that have both. Currencies are never added together.
- Actual cost only where `can_see_auto_cost(user, project)`.
- Queries must not grow with members or work items (per-project queries are fine).
- Text in 24 locales in both locale folders, then `pnpm --filter @plane/i18n build`. No commits.

## Review Focus

- In a project far from UTC, work finished near midnight lands on the project's day, inside or outside the range.
- A one-day range (`from == to`) works.
- A team with no members, or only removed ones, shows zeros and not an error.
- A workspace with no estimate attribute shows a note in those views, and no figures that read as zero effort.
- A time estimate in days is turned into the same hours logged time uses.

---

### Task 1: API

**Files:**

- Create: `apps/api/plane/utils/team_dashboard.py`, `apps/api/plane/app/views/workspace/team_dashboard.py`,
  `apps/api/plane/billing/migrations/0033_register_team_dashboard_flag.py`
- Modify: `billing/services/entitlements.py` (`TEAM_DASHBOARD_FLAG_CODE`, `team_dashboard_rejection`),
  `billing/signals.py`, `app/urls/workspace.py`, the views `__init__`
- Test: `apps/api/plane/tests/contract/app/test_team_dashboard_app.py`

**Interfaces:**

- Produces: `build_team_dashboard(user, workspace, start: date, end: date) -> dict` and
  `GET /api/workspaces/<slug>/team-dashboard/?from=YYYY-MM-DD&to=YYYY-MM-DD` answering:

```
{from, to,
 teams: [{id, name, member_ids: [str], figures}],
 members: [{id, display_name, avatar_url, figures}],
 views: {points|time|cost|categories: "ok" | "no_attribute" | "not_available"},
 logged_time: bool,
 category_values: [str]}
figures = {delivered, on_time, with_due_date, overdue, logged_seconds,
           points: {estimated, spent, measured}, time: {estimated, spent, measured},   # time in hours
           cost: [{currency, estimated, spent, measured}], categories: {label: count}}
```

- [ ] Write failing tests: 403 for a member, for either flag off; 400 for a bad or too long range; default
      range; delivered inside the range edges (including a non-UTC project and `from == to`); on time; overdue
      at the end of a past range; logged time by start day; shared item once per team, once per member; a
      member in two teams; removed member and empty team; points over items with both; time estimate in days;
      rolled-up parent left out; two currencies; cost left out for an admin whose plan hides spend; category
      counts merged by name; `no_attribute` views.
- [ ] Run, expect FAIL (404 / import error).
- [ ] Implement. Reuse `estimate_readings`, `spend_readings`, `rolled_up_parent_ids`, `UNIT_SECONDS`,
      `can_see_auto_cost`, `STILL_OPEN`.
- [ ] Run until green; `ruff format` and `ruff check`.

### Task 2: Web

**Files:**

- Create: `apps/web/components/team-dashboard/{service.ts,root.tsx,view.tsx}`, `view.test.tsx`, `root.test.tsx`,
  the route page `teams/dashboard/page.tsx`
- Modify: `app/routes/core.ts`, `components/teams/teams-sidebar-menu.tsx` (+test),
  `components/navigation/app-rail-hoc.tsx` (+test), `packages/i18n` (`team_dashboard.*`)

**Interfaces:** consumes the response of Task 1.

- [ ] Write failing tests: five view buttons; teams ordered by name and opening to their members; each view's
      columns and its note when not `ok`; a dash for a share of nothing; sorting; empty workspace links to the
      Teams page; presets 30/90 ask for the right dates; the menu shows Dashboard first for admins only; the
      Teams rail opens it only for admins with the flag.
- [ ] Run, expect FAIL. Implement. Whole web suite, `tsc`, `oxlint`.

### Task 3: Demo data

**Files:** Modify `apps/api/plane/utils/demo_seed.py`, `tests/unit/utils/test_demo_seed.py`.

- [ ] Failing test: after seeding, `build_team_dashboard` over the last 90 days has `ok` in all four views and
      figures above zero; running `seed_demo_extras` twice adds nothing the second time.
- [ ] Implement: a categories and a cost (IRR) attribute with values for DPLT and DMOB, hourly rates for the
      demo people and the owner where none exists. Run on the local workspace with `--extras-only`.

### Task 4: Browser check

- [ ] localhost:3000/test/teams/dashboard/: figures against a direct query for one team; each view; a custom
      range; desktop, 375px and RTL; no page-level horizontal scroll; no new console errors.
