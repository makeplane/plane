# Estimate accuracy on the project dashboard

## Intent

A team member opens the project dashboard and sees how accurate the team's estimates are: how often the spend
matched the estimate, in which direction it missed, for which estimate sizes, and which work items missed most.

## Decisions (confirmed with the developer, 2026-12-10)

| Topic      | Decision                                                                               |
| ---------- | -------------------------------------------------------------------------------------- |
| Question   | The accuracy of the team's estimates                                                   |
| Data       | A new endpoint compares estimate and spend on the server                               |
| Measured   | Only completed work items that have both an estimate and a spend                       |
| "Accurate" | Points and categories: the same scale value. Time and cost: within 20% of the estimate |
| People     | The team as a whole; no ranking of members                                             |

## Approaches

1. **A dedicated endpoint (picked).** One request; guest and cost visibility rules apply where the data is read.
   Costs backend code and tests.
2. **Compute in the browser, as the Analytics radar does.** No backend work, but every work item is paged in.
3. **Extend the module report.** Least code, but work items outside modules are missed.

## What the user sees

A section on the dashboard between the work item charts and the module section.

```text
Estimate accuracy                                          [Points v]
[Accurate 40%] [Total deviation +18%] [Over 3] [Under 2]
By estimated value
  3    [under|accurate|over]   2 items, average spend 3
  13   [under|accurate|over]   2 items, average spend 5
Largest misses
  DSH-12  Checkout page        estimated 13, spent 5      -62%
Measured: 5 of 12 completed work items (4 without an estimate, 3 without spend)
```

- The picker offers the project's active attributes; the primary one is selected first.
- Total deviation = (sum of spend − sum of estimates) ÷ sum of estimates, over measured items. Categories cannot
  be added up, so they have no total deviation and no averages.
- Over and under: spend above or below the estimate. For categories, later or earlier on the scale.
- "By estimated value" lists only values that have measured items, in scale order.
- Largest misses: up to 5 work items outside "accurate", biggest relative difference first (categories: most scale
  steps). Each opens its work item.
- Nothing measured: the coverage line and a short "not enough data yet" message, no figures.
- Fewer than 5 measured items: a short "small sample" note beside the figures.

## What counts

- Completed = state group `completed`. Cancelled and unfinished work is left out.
- Estimate: the primary attribute reads the work item's own value, other attributes their stored value.
- Spend: points and categories use the value picked as spend; time uses finished time logs in the attribute's
  unit; cost uses the time logs priced with members' hourly rates.
- When the estimate rollup is on, work items with sub-work items are left out for points, time and cost.
- **Builder's call:** a cost spend that is partly unpriced (a log without a rate) is left out, so it cannot read
  as "under". An estimate of zero is left out. Both count as "without spend" / "without estimate".
- The existing time conversion is kept: a day is 24 hours, a week 7 days, a month 30 days. Estimates in days or
  longer therefore read as "under" for teams that mean working days. Hours are unaffected.

## Access and gating

- Project admins, members and guests; a guest without "view all" only counts their own work items.
- Cost is shown only to those who may see rates; others get a "you cannot see cost" message for that attribute.
- New flag `estimate_accuracy`, boolean, granted to every plan (billing migration 0031). The section also needs the
  estimate spend feature. With either off the section is not shown.
- The section is not shown when the project has no active attribute.

## API

`GET /api/workspaces/<slug>/projects/<project_id>/estimate-accuracy/?estimate_id=<uuid>`

Returns the attributes, the selected one, the coverage counts, the four figures, the per-value rows and the largest
misses. 404 for an unknown project, 400 for an unknown attribute, 403 `feature_not_in_plan` when gated.

## Constraints

- User-facing strings go through i18n for every locale (English and Persian reviewed).
- Builds on the uncommitted dashboard and module report work, so they are committed first or together.

## Non-goals

- Per-member or per-module accuracy, trend over time, date filter, export, editing estimates from the dashboard.
- The Analytics radar and the module section stay as they are.

## Testing

- API tests: each attribute type, the 20% boundary, unfinished and unmeasurable items, rollup parents, partly
  priced cost, cost visibility, guest scoping, flag off.
- Web tests: figures, the empty and small-sample states, the attribute picker, the section hidden when gated.

## Left to the builder

Layout and bar drawing (reuse the dashboard's styles), caching.
