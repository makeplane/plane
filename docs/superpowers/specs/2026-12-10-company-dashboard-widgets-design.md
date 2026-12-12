# Company dashboard: four widgets for senior managers

Extends `2026-12-10-company-dashboard-design.md`. Everything there (viewers, access rule, definitions, non-goals)
still holds unless this document says otherwise.

## Intent

A senior manager sees where a decision is needed, whether work is piling up, how serious the lateness is, and how
far the figures can be trusted.

## Goals and non-goals

- Four widgets: modules at risk, created against delivered, age of overdue work, planning health.
- No money, no score, no ranking, no work item names. Module names are shown.
- No new flag: the widgets live under `company_dashboard`, enabled on all plans (confirmed by the developer).
- No new tables, no stored history, no new filters.

## Approaches

1. **Extend the existing live endpoint (picked).** One request, one access rule, same period and workspace
   selectors. The request does more work.
2. **One endpoint per widget.** Widgets load independently, but the access rule and the base queries are repeated.
3. **Nightly snapshots.** Already rejected for this dashboard: figures would be up to a day old.

## What the user sees

```text
 Projects      Open      Delivered      Overdue

 Created and delivered per week                       Open work grew by 12 in this period

 Modules at risk                                      3 open modules have no due date
 Module      Project     Due          Open    Why
 Checkout    Mobile      5 Dec           6    5 days late
 Reports     Website     22 Dec         14    About 18 days over at this pace
 Search      Website     30 Dec          4    Nothing delivered in 30 days

 Age of overdue work              Planning health (open work)
 1-7 days      4                  No assignee     60%  (25 of 42)
 8-30 days     2                  No due date     80%  (34 of 42)
 Over 30 days  1                  No estimate     30%  (9 of 30)

 Projects (as today)
 Members (as today)
```

The workspace selector applies to everything. The 30/90 day selector applies to the weekly chart only; the three
other widgets are as of now, and say so.

## Definitions

"Today" is each project's day. Drafts, triage and deleted items are never counted. "Open" and "overdue" mean what
they mean in the summary tiles.

### Modules at risk

Judged: modules that are not archived, not completed or cancelled (paused ones are judged), with a due date, in a
non-archived project that has modules turned on, with at least one open work item.

A module's work items are those the module tree already counts (`module_scope`): its own, its child modules', and
sub-work items without a module of their own. Archived work items are left out, as there.

| Verdict           | Rule                                                                        |
| ----------------- | --------------------------------------------------------------------------- |
| Late              | Due date before today                                                       |
| Over at pace      | Open items x window days / delivered in window > days left (today included) |
| Nothing delivered | No delivery in the window and 30 or fewer days left                         |

- Window: the last 30 days, or the days since the module's start date when that is shorter.
- A module that starts in the future, or started fewer than 7 days ago, is judged for lateness only.
- Order: late modules first (most days late), then over at pace (most days over), then nothing delivered
  (nearest due date). At most 10 rows are shown, with the total count.
- The module name links to the module only when the viewer is a member of its project.
- The card says how many open modules have no due date, so an empty list is not read as "all is well". With no
  dated module at all it says that nothing can be judged.

### Created and delivered per week

Replaces the "Delivered per week" chart. Same weeks. "Created" is work items created in the week, archived or not,
leaving out those now cancelled. "Delivered" is unchanged. Under the title: created minus delivered over the
period, said as "open work grew by N", "shrank by N" or "did not change". The wording is an approximation: work
that was cancelled or reopened is not traced.

### Age of overdue work

The overdue items of the summary, by days past due: 1 to 7, 8 to 30, more than 30. The three add up to the
Overdue tile.

### Planning health

Over open work items:

- **No assignee:** no active assignee.
- **No due date.**
- **No estimate:** no value on the project's primary estimate attribute. Counted only in projects that have one,
  and without parents whose figure is rolled up from sub-work items. With no such project the line is a dash.

Each line shows the percentage and the counts it came from; with nothing to count it is a dash.

## Constraints

- Queries must not grow with the number of members or work items. Module scope and estimate presence may query per
  project.
- Text in all locales, in both locale folders. Right-to-left and narrow screens as the rest of the page.
- Both series of the chart are told apart by more than colour (legend and values).

## Testing

- API: each verdict and its edges (due today, future start, young module, no delivery with far due date, child
  modules, module view off, archived module); created counts and cancelled exclusion; age bucket edges and their
  sum; each planning line; nothing from a workspace the viewer does not administer.
- Web: each widget's filled and empty states, the module link rule, the chart legend.
- Browser: real local data, then mocked responses for the filled state, at desktop, 375px and RTL.

## Left to the builder

Component split, response field names, drawing of the bars.
