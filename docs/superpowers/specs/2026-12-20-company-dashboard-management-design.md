# Company dashboard: management reports (design)

**Date:** 2026-12-20
**Status:** approved (option B: three tabs)
**Scope:** `/<workspace>/dashboard/` (the company dashboard), backend `plane/utils/company_dashboard.py`, endpoint `GET /api/users/me/company-dashboard/`.

## Intent

Give a workspace administrator one page that answers three questions at a glance:

1. **Tasks:** is the work moving, and what is late or at risk?
2. **Cost:** are projects within their budget, and how much labour cost has been logged?
3. **People:** is each person's allocated time turned into logged time, and is anyone idle, overloaded or missing a rate?

## Goals

- Keep everything the page shows today (summary, flow, modules at risk, overdue age, planning gaps, projects, members) and move it into the tabs below.
- Add a **Cost** tab: budget against actual per project, and logged labour cost per currency.
- Add a **People** tab: allocation against logged time per person, open work per person, and cost per person where the viewer may read rates.

## Non-goals

- No new write paths and no editing from the dashboard.
- No forecasting, no invoices, no currency conversion.
- No change to how estimates or rates are entered.

## Anti-goals

- Never add amounts in different currencies together.
- Never show one person's rate or cost to someone who may not read rates (same rule as `visible_rate_member_ids` and `can_see_auto_cost`).
- Never make the Tasks tab slower for workspaces that lack the new flags.

## Layout

```
[ summary cards: projects | open | delivered | overdue ]   (all tabs)
[ period 30/90 days | workspace picker ]
Tabs:  Tasks | Cost | People
Tasks:  flow chart · modules at risk · overdue age · planning gaps · projects table
Cost:   per-currency totals · budget vs actual per project · weekly cost trend
People: capacity table (allocated %, logged hours, utilization, open, overdue, delivered on time, cost*) · *shown only where rates are visible
```

## Data and rules

### Cost (flag `company_dashboard_cost`)

- **Budget** of a project = sum of the numeric values of its primary estimate when that estimate is of type `cost`, read with `estimate_readings`. Work items without a value are not counted; the count is shown.
- **Actual** of a project = sum of logged time priced with the rate in force on the day each log started (`auto_cost_spend`, in the project's currency). Logs without a rate are counted as "unpriced hours", never guessed.
- **Used %** = actual / budget, only when budget > 0 and every counted item has a rate.
- Projects whose cost is not visible to the viewer (`can_see_auto_cost` is false) are left out of the tab, with the same note style as the existing "excluded workspaces" line.
- **Trend:** priced cost per week for the period, per currency (same weekly buckets as the flow chart).
- Totals are per currency. A project's currency is `Project.currency`.

### People (flag `company_dashboard_capacity`)

- **Allocated %** = sum of `ProjectMember.time_allocation_percent` over the person's active projects in covered workspaces (0 when none is set; shown as "not set" when no project has a value).
- **Capacity hours** for the period = `days × 5/7 × 8 × allocated% / 100`. The 5-of-7 workweek and 8-hour day are constants in one place (`CAPACITY_HOURS_PER_DAY`, `CAPACITY_WORKDAYS_PER_WEEK`). They are assumptions to confirm with the team; a later setting can replace them.
- **Utilization %** = logged hours in the period / capacity hours. Shown as "—" when capacity is 0.
- **Open** = open work items the person owns in active projects. **Overdue** and **delivered on time** reuse the Tasks figures.
- **Cost** = priced logged time in the period, per currency, only for people in `visible_rate_member_ids(viewer, workspace)`. Others see "—".
- **Missing rate:** a person who logged time without a rate in force is flagged.

## Feature flags

Following AGENTS.md, both new capabilities are registered in `apps/api/plane/billing`:

| Code                         | Shows                            | Default                                                                                  |
| ---------------------------- | -------------------------------- | ---------------------------------------------------------------------------------------- |
| `company_dashboard_cost`     | Cost tab                         | Inactive row, enabled on every plan (same convention as `time_allocation`, billing 0039) |
| `company_dashboard_capacity` | Capacity table on the People tab | Same                                                                                     |

The existing `company_dashboard` flag keeps gating the whole page. A workspace whose plan lacks a new flag does not see its tab; the tab is absent, not disabled.

The developer has not answered whether the flags should exist; this design uses the AGENTS.md default and the answer can change them.

## Response shape (additions only)

```
cost:      { currencies: [{ currency, budget, actual, unpriced_seconds }],
             projects: [{ id, name, workspace_slug, currency, budget, actual, used_percent, unpriced_seconds, unvalued_items }],
             trend: [{ start, end, currency, actual }],
             hidden_projects: int } | null
columns:   { ..., cost: bool, capacity: bool }
members[]: + { allocated_percent: int | null, capacity_hours: float | null, logged_seconds (existing),
               utilization_percent: int | null, open: int, cost: [{ currency, amount }] | null }
```

`cost` is `null` when the flag refuses or no covered workspace can price time. `members[].cost` is `null` for people the viewer may not see.

## Approaches considered

- **A: two sections on the current page.** Smallest change, but the page stays long and mixes the three questions.
- **B: three tabs (chosen).** Each question has its own view; the summary stays on top.
- **C: project and module reports only, no people table.** Less work, but it removes the HR view the user asked for.

## Constraints

- Django 5 backend; figures are computed per request with a fixed number of queries (an existing test checks that the count does not grow with members).
- Web: React, SWR, Propel components; `@plane/i18n` keys in all locales; RTL layout.
- No new dependencies.

## Left to the builder

- Exact column widths and the chart library used by the existing `FlowChart` (reuse it for the cost trend if the shape fits).
- Whether the tab state is kept in the URL (`?tab=cost`). Default: keep it in component state.
