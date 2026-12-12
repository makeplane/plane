# Company dashboard across workspaces

## Intent

Company managers who oversee the execution of projects open one page and see, across every workspace they
administer, which projects are falling behind and how each member of the company is performing.

## Goals

- One page that covers all the workspaces the viewer administers, or one of them.
- Show project health and member performance with the same definitions as the project dashboard.
- Leave the judgement about people to the manager.

## Non-goals

- No composite score and no ranking of members.
- No stored history or snapshots, no export, no custom date range.
- No money: no costs, no hourly rates.
- No work item names or lists, and no page per member.
- No new role and no change to who can open a project.

## Anti-goals

- A page that reads as a leaderboard.
- Figures that contradict the project dashboard.
- Anyone seeing figures of a workspace they do not administer.

## Decisions (confirmed with the developer, 2026-12-10)

| Topic       | Decision                                                                          |
| ----------- | --------------------------------------------------------------------------------- |
| Viewers     | Workspace admins; each sees only the workspaces they administer                   |
| Performance | Several measures side by side, without a score                                    |
| Build       | Live computation on the server, one request                                       |
| Period      | Last 30 or 90 days                                                                |
| Assignees   | A work item with several assignees counts for each of them                        |
| Archived    | Completed work that was archived still counts as delivered                        |
| Projects    | Figures of every project of an administered workspace, joined or not, private too |

## Approaches

1. **Live computation on the server (picked).** Always current; the access rule and the merging of one person's
   figures over workspaces live in one place. The page gets slower as data grows.
2. **One report per workspace, merged in the browser.** Reuses the usual permission guard, but needs several
   requests and puts the merging of member figures in the browser.
3. **Nightly snapshots.** Fast and gives long trends, but figures are up to a day old, it needs new tables and a
   job, and there is no history before launch.

## What the user sees

A new "Dashboard" entry in the app navigation, shown to admins of the current workspace, at
`/:workspaceSlug/dashboard`.

```text
Company dashboard                              [All my workspaces v]  [30 days | 90 days]

 Projects 3      Open 42      Delivered 18      Overdue 5

 Delivered per week
 ▂ ▅ ▃ ▇ ▆

 Projects
 Project        Workspace   Progress   Open   Overdue   Delivered   Estimate accuracy
 Mobile app     test        ████░ 62%    14         4           7   57% of 7
 Website        jadid       ██░░░ 31%     9         1           2   —

 Members
 Member     Delivered   On time      Overdue   Logged time   Estimate accuracy
 Ali               11   80% of 10          1        46h 30m  64% of 11 (over 3, under 1)
 Sara               7   —                  4         12h 0m  —
 Work with several assignees counts for each. These figures do not measure difficulty or quality.
```

- Projects are ordered by overdue (most first), then by progress (least first).
- Members are ordered by name. Every column can be sorted by the viewer.
- A project name links to its project dashboard only when the viewer is a member of that project.
- A percentage always shows how many work items it was taken from; with none it is a dash.
- Loading, error (with retry), and "no projects yet" states. A viewer who administers no workspace sees a short
  "for workspace admins" message.
- Works in right-to-left languages and on a narrow screen (tables scroll inside their card).

## Definitions

Dates are read in each project's timezone, as the project dashboard does. Archived projects, drafts, triage items
and deleted items are never counted.

| Figure            | Meaning                                                                                      |
| ----------------- | -------------------------------------------------------------------------------------------- |
| Open              | Not completed or cancelled, and not archived                                                 |
| Overdue           | Open with a due date before today                                                            |
| Progress          | The project dashboard's progress (archived items left out, so both pages show the same)      |
| Delivered         | In a completed state with a completion date inside the period, archived or not               |
| On time           | Delivered items with a due date, completed on or before it                                   |
| Logged time       | The member's finished time logs that started inside the period (running and paused excluded) |
| Estimate accuracy | Delivered items measured on their project's primary estimate attribute                       |

- Estimate accuracy follows the project dashboard's rules (same scale value for points and categories, within 20%
  for time and cost, parents left out when their figures are rolled up). Verdicts, not amounts, are added across
  projects, so different scales and currencies never mix.
- The period is today and the 29 or 89 days before it. Weeks of the chart are counted back from today, so the
  oldest bar may cover fewer days.
- Delivered, on time, logged time and estimate accuracy are for the period; open, overdue and progress are as of
  now. The project dashboard's estimate accuracy covers all time, so the two pages can show different accuracy.
- `days` is 30 (default) or 90; anything else is refused (400).
- Summary totals count each work item once, however many assignees it has. The members table counts it per
  assignee. Members with no activity are listed with zeros.
- Members listed are the active, non-bot members of the covered workspaces, one row per person across workspaces.
  Work of someone who has left still counts for projects and totals.

## Access and feature flags

- `GET /api/users/me/company-dashboard/?days=30|90&workspace=<slug>`, signed-in users only.
- Covered workspaces: those where the viewer is an active admin and the plan includes `company_dashboard`.
- Asking for a workspace outside that set is refused (403). An empty set is refused (403).
- A workspace the viewer administers whose plan lacks the flag is named in a note on the page.
- New flag `company_dashboard` (boolean), registered and enabled on all plans.
- Logged time only comes from workspaces that have time tracking; estimate accuracy only from workspaces that have
  both estimate accuracy and estimate spend. A column with no source at all is hidden.

## Constraints

- Builds on the project dashboard and estimate accuracy work, which is not committed yet.
- The share of the code that reads estimates and spend moves from the project accuracy view into a shared module;
  the project endpoint keeps its behaviour.
- Counts use grouped queries; the number of queries must not grow with the number of members. Estimate accuracy may
  query per project that has delivered work.
- Text in all locales, in both locale folders.

## Testing

- API: admin sees their workspaces and nothing of others; member, guest, inactive admin and signed-out users are
  refused; flag off; each definition above, including the period edges, several assignees, archived work and a
  person in two workspaces.
- Web: states, sorting, workspace and period selectors, dashes for empty percentages, hidden columns, who sees the
  navigation entry.
- Browser: the empty state on real local data; the filled state with mocked responses, so local data is not changed.

## Left to the builder

Component split, the response's field names, the chart's drawing (following the project dashboard's style), and the
placement of the navigation entry in the non-modern template.
