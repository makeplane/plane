# Team Dashboard Charts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task.

**Goal:** Four charts above the team dashboard table that follow the date range.

**Architecture:** The report gains `overall` (distinct figures the team rows cannot be added into). A new
`charts.tsx` draws four cards from the report, with plain elements as the other dashboards do.

**Tech Stack:** Django/DRF, React, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-10-team-dashboard-charts-design.md`

## Global Constraints

- Work on `local-dev`; commit nothing.
- Flag `team_dashboard` only; no new flag.
- Strings under `team_dashboard.*` in 24 locales, in both locale directories.

## Review Focus

- A range that ends after today, or lies wholly after it.
- A work item shared by two teams: once overall, once for each team.
- Nothing delivered in the range: every chart says so instead of drawing empty axes.
- A year-long range (53 bars) on a phone.
- Category or time attribute missing or not in the plan.

### Task 1: `overall` in the report

**Files:** `apps/api/plane/utils/team_dashboard.py`, `apps/api/plane/tests/contract/app/test_team_dashboard_app.py`

**Produces:** `overall: {delivered: int, weeks: [{start, end, delivered}], categories: {str: int}}`

- [ ] Failing tests: shared item once; weeks counted back from the range end; future end stops at today.
- [ ] Implement; run the file until green.

### Task 2: the charts

**Files:** create `apps/web/components/team-dashboard/charts.tsx` and `charts.test.tsx`; modify `view.tsx`,
`service.ts`.

**Consumes:** `overall` from Task 1. **Produces:** `TeamDashboardCharts({ data }: { data: TTeamDashboard })`.

- [ ] Failing tests: one card per chart, values readable as text, order of teams, states when unavailable.
- [ ] Implement; run the web suite.

### Task 3: translations

- [ ] Add the new keys to all locales, rebuild `@plane/i18n`, run `sync:check`.
