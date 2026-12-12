# Project Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clicking a project's name in the Projects menu opens a dashboard with its work item statistics and module progress.

**Architecture:** A new read-only endpoint aggregates a project's work items in one query. A new project route renders the figures and embeds the module section of the Home project report. The sidebar name click and the project navigation point at the route while the `project_dashboard` flag is open.

**Tech Stack:** Django REST + pytest (`apps/api`), React Router + SWR + MobX + Vitest (`apps/web`), `packages/i18n`.

**Spec:** `docs/superpowers/specs/2026-12-10-project-dashboard-design.md`

## Global Constraints

- Flag code `project_dashboard`, boolean, category `general`, granted to every plan, catalogue row `is_active=False`.
- Progress % = completed ÷ (total − cancelled), whole percent rounded half up, 0 when the divisor is 0.
- Overdue = `target_date` before today in the project's `timezone`, state group neither `completed` nor `cancelled`.
- Counted work items are `Issue.issue_objects` of the project (no archived, draft or intake); sub-work items count.
- Guests without `guest_view_all_features` count only work items they created.
- User-facing strings go through i18n for every locale (read the `translate` skill before editing locale files).
- **No commits unless the developer asks.** Every task ends with its tests, types and lint green instead.
- The Home report files are uncommitted work this feature builds on: do not revert or restructure them beyond Task 3.
- Web checks, from `apps/web`: `npx vitest run`, `npx tsc --noEmit`; from the repo root `npx oxlint <files>`, `npx oxfmt <files>`.
- API tests: `docker compose -f docker-compose-test.yml run --rm --build api-tests pytest <path>`.

## Review Focus

- Every work item cancelled → progress 0, no division error (Task 1).
- A work item with no state → counted as backlog, so the donut still adds up to Total (Task 1).
- A work item due today → not overdue (Task 1).
- Ctrl/⌘-click on a project name → the new tab opens the dashboard, not the old default tab (Task 4).
- Switching from one project's dashboard to another → never shows the previous project's figures (Task 2).

## File Structure

| File                                                                                           | Responsibility                                                  |
| ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| `apps/api/plane/utils/project_dashboard.py` (new)                                              | Visible work items and the figures                              |
| `apps/api/plane/app/views/project/dashboard.py` (new)                                          | The endpoint and its gate                                       |
| `apps/api/plane/billing/migrations/0030_register_project_dashboard_flag.py` (new)              | Flag registration                                               |
| `apps/web/components/project/dashboard/` (new)                                                 | `service.ts`, `helpers.ts`, `view.tsx`, `root.tsx`, `access.ts` |
| `apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/dashboard/` (new) | `layout.tsx`, `header.tsx`, `page.tsx`                          |

---

### Task 1: Dashboard endpoint and feature flag

**Files:**

- Create: `apps/api/plane/utils/project_dashboard.py`, `apps/api/plane/app/views/project/dashboard.py`, `apps/api/plane/billing/migrations/0030_register_project_dashboard_flag.py`
- Modify: `apps/api/plane/app/views/__init__.py`, `apps/api/plane/app/urls/project.py`, `apps/api/plane/billing/services/entitlements.py`, `apps/api/plane/billing/signals.py`, `apps/api/plane/app/views/estimate/module_report.py`
- Test: `apps/api/plane/tests/contract/app/test_project_dashboard_app.py`

**Interfaces:**

- Produces: `visible_work_items(project, user) -> QuerySet`; `project_dashboard_figures(issues, today: date) -> dict`.
- Produces: `PROJECT_DASHBOARD_FLAG_CODE`, `PROJECT_DASHBOARD_NOT_IN_PLAN_MESSAGE = "داشبورد پروژه در پلن این ورک‌اسپیس فعال نیست."`, `project_dashboard_rejection(workspace)`.
- Produces: `GET /api/workspaces/<slug>/projects/<uuid:project_id>/dashboard/` → `{total, backlog, unstarted, started, completed, cancelled, overdue, progress, priority: {urgent, high, medium, low, none}}`.

- [ ] **Step 1: Write the failing contract tests** (fixtures like `test_project_module_report_app.py`: `project`, and a `dashboard_flag` that creates the `free` plan then an active `project_dashboard` flag)

| Test                                                    | Setup → assertion                                                                                                                                                            |
| ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test_counts_by_state_group_and_priority`               | one item per group, priorities `urgent` and `high`, rest default → `total == 5`, each group `== 1`, `priority == {"urgent": 1, "high": 1, "medium": 0, "low": 0, "none": 3}` |
| `test_progress_leaves_cancelled_out_and_rounds_half_up` | 1 completed, 7 unstarted, 2 cancelled → `progress == 13`                                                                                                                     |
| `test_all_cancelled_has_zero_progress`                  | 2 cancelled → `progress == 0`                                                                                                                                                |
| `test_item_without_state_counts_as_backlog`             | `Issue.objects.filter(pk=...).update(state=None)` → `backlog == 1`, `total == 1`                                                                                             |
| `test_overdue_uses_project_today_and_open_items_only`   | project `timezone="Asia/Tehran"`; open items due yesterday, today, tomorrow; completed and cancelled due yesterday → `overdue == 1`                                          |
| `test_guest_without_view_all_counts_only_own_items`     | guest member, one own item and one of another user → `total == 1`; with `guest_view_all_features=True` → `total == 2`                                                        |
| `test_unknown_project_is_not_found`                     | project of another workspace in the URL → status in (403, 404)                                                                                                               |
| `test_refused_when_the_plan_does_not_grant_the_flag`    | with `dashboard_flag` → 403, `data["code"] == "feature_not_in_plan"`                                                                                                         |

- [ ] **Step 2: Run them** — `pytest plane/tests/contract/app/test_project_dashboard_app.py`; expected: all fail with 404 (no route).
- [ ] **Step 3: Implement** the two util functions (one `aggregate` with filtered `Count`s), `ProjectDashboardEndpoint(BaseAPIView)` with `@allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])`, the URL (name `project-dashboard`), the export, the rejection helper, `project_dashboard` in `DEFAULT_ON_FOR_NEW_PLANS`, and migration 0030 (copy 0029; depends on `0029_register_teams_flag`; name `داشبورد پروژه`). Make `module_report.py` use `visible_work_items` instead of its inline guest filter.
- [ ] **Step 4: Run** the new file, `test_project_module_report_app.py` and `plane/billing/tests`; expected: PASS.

### Task 2: Dashboard page

**Files:**

- Create: `apps/web/components/project/dashboard/{service.ts,helpers.ts,view.tsx,root.tsx,access.ts}`, the three route files
- Modify: `apps/web/app/routes/core.ts` (inside the Project Detail layout), `packages/i18n/src/locales/*/project.json`
- Test: `apps/web/components/project/dashboard/{helpers.test.ts,view.test.tsx,root.test.tsx}`

**Interfaces:**

- Consumes: the endpoint of Task 1.
- Produces: `type TProjectDashboard` (the response); `new ProjectDashboardService().get(workspaceSlug, projectId): Promise<TProjectDashboard>`.
- Produces: `projectDashboardUrl(workspaceSlug, projectId): string` → `/${workspaceSlug}/projects/${projectId}/dashboard`.
- Produces: `PROJECT_DASHBOARD_FLAG_CODE = "project_dashboard"`, `useProjectDashboardAccess(workspaceSlug?: string): boolean | undefined` (wraps `useWorkspaceFeatureAccess`).
- Produces: `ProjectDashboardView({data?, isLoading, error?, onRetry})` (presentational), `ProjectDashboardRoot({workspaceSlug, projectId})` (SWR key `["projectDashboard", workspaceSlug, projectId]`).
- i18n keys under `project_dashboard.`: `title, progress, total, in_progress, overdue, status_title, priority_title, empty, error, retry, not_in_plan`.

- [ ] **Step 1: Write the failing tests**
  - `helpers`: `projectDashboardUrl("acme","p1") === "/acme/projects/p1/dashboard"`.
  - `view`: data `{total: 8, started: 3, overdue: 2, progress: 25, …}` shows `25%`, `8`, `3`, `2`; `total: 0` shows `project_dashboard.empty` and no chart; `error` shows the error text and a retry button that calls `onRetry`; `error.code === "feature_not_in_plan"` shows `not_in_plan` and no retry; `isLoading` shows a loader.
  - `root` (service mocked): rerender from `p1` to a still-pending `p2` → `p1`'s `25%` is gone.
- [ ] **Step 2: Run** `npx vitest run components/project/dashboard`; expected: FAIL, modules missing.
- [ ] **Step 3: Implement.** Four tiles reuse `StatWidget`; the state donut reuses `donutArcs`; priority bars reuse `ToneBar`'s markup style. Header follows `modules/(list)/header.tsx` (`CommonProjectBreadcrumbs` + a "Dashboard" crumb). Strings in all locales.
- [ ] **Step 4: Run** tests, `tsc`, lint, format, and `pnpm --filter @plane/i18n check:sync`; expected: PASS.

### Task 3: Module section on the dashboard

**Files:**

- Modify: `apps/web/components/home/home-project-report-card.tsx`, `apps/web/components/project/dashboard/root.tsx`
- Test: `apps/web/components/home/home-project-report-card.test.tsx`, `apps/web/components/project/dashboard/root.test.tsx`

**Interfaces:**

- Produces: `HomeProjectReportCard` gains `variant?: "card" | "embedded"` (default `"card"`). `"embedded"` leaves out the project logo and name and the four `StatWidget`s; the attribute picker, both charts and the module list stay.

- [ ] **Step 1: Write the failing tests**: embedded renders no project name and no `home.project_report.widgets.progress`, but renders the module names; the default renders both. `root` renders the section only when `project.module_view` is true and the `project_report` flag is allowed (three cases: on; module view off; flag off).
- [ ] **Step 2: Run** them; expected: FAIL.
- [ ] **Step 3: Implement** the variant and render the section under the figures.
- [ ] **Step 4: Run** tests, `tsc`, lint, format; expected: PASS.

### Task 4: Navigation

**Files:**

- Modify: `apps/web/components/workspace/sidebar/projects-list-item.tsx`, `apps/web/components/workspace/sidebar/project-navigation.tsx`, `apps/web/components/navigation/use-navigation-items.ts`, `apps/web/components/navigation/tab-navigation-utils.ts`, `apps/web/components/project/dashboard/helpers.ts`
- Test: `apps/web/components/project/dashboard/helpers.test.ts`, `apps/web/components/navigation/use-navigation-items.test.ts`

**Interfaces:**

- Consumes: `projectDashboardUrl`, `useProjectDashboardAccess`.
- Produces: `projectNameClick({dashboardAllowed, isAccordionMode, isListOpen, dashboardUrl, defaultTabUrl}): {href: string; navigateTo: string | null; listOpen: boolean}`.
- Produces: navigation item `{key: "dashboard", i18n_key: "project_dashboard.title", name: "Dashboard", href: projectDashboardUrl(...), sortOrder: 0}`, all three project roles, `shouldRender` only when access is `true`; `getTabUrl` maps `dashboard`.

- [ ] **Step 1: Write the failing tests** for `projectNameClick`:

| Case                                            | `href`      | `navigateTo` | `listOpen` |
| ----------------------------------------------- | ----------- | ------------ | ---------- |
| allowed, accordion, closed or open              | dashboard   | dashboard    | `true`     |
| allowed, tabbed                                 | dashboard   | dashboard    | unchanged  |
| not allowed (`false` or `undefined`), accordion | default tab | `null`       | toggled    |
| not allowed, tabbed                             | default tab | default tab  | unchanged  |

and for `useNavigationItems`: access `true` → first item key is `dashboard` (also for a guest); `false` → absent.

- [ ] **Step 2: Run** them; expected: FAIL.
- [ ] **Step 3: Implement.** `ControlLink`'s `href` and `handleItemClick` both use `projectNameClick`, so a modified click opens the same page. Keep closing the extended sidebar when the click navigates. Add the item to both lists (`project-navigation.tsx` keeps its own copy).
- [ ] **Step 4: Run** the full web tests, `tsc`, lint, format; expected: PASS.
- [ ] **Step 5: Apply migration 0030 to the local API** (`docker exec plane-api-1 python manage.py migrate billing`) and check `http://localhost:3000/test/projects/` in a browser: name click opens the dashboard, the figures match the project's work items, a narrow window has no horizontal scroll.
