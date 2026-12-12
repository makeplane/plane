# Project dashboard

## Intent

Clicking a project's name in the Projects menu opens a dashboard of that project, so a member sees where the
project stands and how far it has progressed before opening any work item list.

## Decisions (confirmed with the developer, 2026-12-10)

| Topic   | Decision                                                                            |
| ------- | ----------------------------------------------------------------------------------- |
| Content | Work item statistics and charts, followed by module progress                        |
| Data    | A new endpoint returns all work item figures in one request                         |
| Guests  | See the dashboard; without "view all", only the work items they created are counted |
| Modules | Reuse the Home project report (`module-report` endpoint and its components)         |

## Approaches

1. **A dedicated dashboard endpoint (picked).** One request, includes the overdue count, works for guests. Costs an
   endpoint and its tests.
2. **Compose the existing `advance-analytics` endpoints.** No backend work, but guests are refused, there is no
   overdue count, and priority needs a second request.
3. **Count in the browser from the work item list.** Rejected: slow and paginated on large projects.

## What the user sees

```text
Project name
[Progress %] [Total] [In progress] [Overdue]
[State group donut]          [Priority bars]
Module progress (attribute picker; Epic / Story / Feature)
```

- Progress % = completed ÷ (total − cancelled), whole percent, 0 when there is nothing to count.
- Total counts every work item that is not archived, a draft or in intake; sub-work items count too.
- In progress = state group `started`.
- The donut and the priority bars cover the same work items as Total.
- Overdue = target date before today (project time zone) and state group neither `completed` nor `cancelled`.
- A project with no work items shows zeros and a short "no work items yet" line instead of empty charts.
- Loading shows a loader; a failed request shows an error line with a retry button.

## Navigation

- Route: `/:workspaceSlug/projects/:projectId/dashboard`.
- Clicking the project name in the sidebar opens the dashboard in both navigation modes.
  - Accordion mode: it also opens that project's submenu (it no longer closes it; the chevron still toggles).
  - Tabbed mode: it opens the dashboard even if the user chose another default tab. **Builder's call, check this.**
- A "Dashboard" entry is the first item of the project's submenu and tabs, so the current page is marked and the
  user can return to it. **Builder's call.**
- With the flag off, the entry is hidden, clicking the name behaves as today, and the route shows the
  "not in your plan" message.

## API

`GET /api/workspaces/<slug>/projects/<project_id>/dashboard/`

```json
{
  "total": 0,
  "backlog": 0,
  "unstarted": 0,
  "started": 0,
  "completed": 0,
  "cancelled": 0,
  "overdue": 0,
  "progress": 0,
  "priority": { "urgent": 0, "high": 0, "medium": 0, "low": 0, "none": 0 }
}
```

- Project admins, members and guests; the guest rule is the one `module-report` applies.
- 404 for a project outside the workspace; 403 with `feature_not_in_plan` when the flag is off.

## Module section

- Shows the module charts and the module list of the Home report, with its attribute picker.
- Leaves out that card's project title and its four stat tiles, so the page has a single "progress" figure.
- Hidden when the `project_report` flag is off or the project has modules switched off.

## Feature flag

`project_dashboard`, boolean, granted to every plan, registered like `teams` (billing migration 0030).

## Constraints

- The module report code is not committed yet. The dashboard depends on it, so it is committed first or together.
- User-facing strings go through i18n for every locale (English and Persian reviewed).

## Non-goals

- Project cards, breadcrumbs, search results and "copy link" keep pointing at work items.
- No date filter, assignee workload, burn-down chart, export, or editable widgets.

## Testing

- API contract tests: each count, overdue boundaries, progress with cancelled items, guest scoping, 404, flag off.
- Web unit tests: name click in both navigation modes and with the flag off, the Dashboard entry, the page's
  empty and error states, the module section being hidden.

## Left to the builder

Component layout and chart drawing (reuse the report's SVG helpers), caching, and the dashboard header.
