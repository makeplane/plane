# Company Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One page where a workspace admin sees project health and member performance across every workspace they administer.

**Architecture:** One live endpoint, `users/me/company-dashboard/`, works out the covered workspaces and returns summary, weekly trend, project rows and member rows. The web page renders that one response; sorting happens in the browser.

**Tech Stack:** Django/DRF, pytest; React Router, SWR, Propel, `@plane/i18n`, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-10-company-dashboard-design.md`

## Global Constraints

- Viewers: active workspace admins (role 20) only; nothing of a workspace they do not administer is ever returned.
- Flag `company_dashboard`, boolean, all plans, catalogue row inactive on registration (convention of migrations 0030/0031).
- `days` is 30 (default) or 90; anything else 400.
- No composite score, no ranking, no money, no hourly rates, no work item names.
- Archived projects, drafts, triage and deleted items are never counted.
- Work on the current checkout (`local-dev`), which holds uncommitted work this builds on. **No commits** (repo rule: commit only when asked), so there are no commit steps.
- API tests run from the repo root: `docker compose -f docker-compose-test.yml run --rm api-tests pytest <path> -q -n 1 -p no:cacheprovider`. Lint the same way with `ruff check` and `ruff format --check` on touched files.
- Web, from `apps/web`: `npx vitest run <path>`, `npx tsc --noEmit`; from the root: `npx oxfmt <files>`, `npx oxlint --deny-warnings <files>`. The TS lib has no `toSorted`.
- Locales: 24 languages in BOTH `packages/i18n/src/locales` and `packages/i18n/locales`, then `pnpm --filter @plane/i18n build`.
- Navigation placement (developer, 2026-12-10): a "Dashboard" link in the Workspace group of the sidebar, after Projects; in the Modern template that group is the Work Spaces hub, which is also active on the page.

## Review Focus

1. A removed assignee (soft-deleted `IssueAssignee`) must not be credited — Task 3.
2. A work item with no state counts as open, as on the project dashboard — Task 2.
3. A project far from UTC: overdue and the period follow the project's own day — Task 2.
4. An administered workspace with no projects gives zeros and an empty table, not an error — Task 2.
5. A cost primary attribute the plan cannot price gives no accuracy (dash), never 0% — Task 3.

---

### Task 1: Share the estimate reading code

**Files:**

- Create: `apps/api/plane/utils/estimate_readings.py`
- Modify: `apps/api/plane/utils/estimate_accuracy.py`, `apps/api/plane/app/views/estimate/accuracy.py`
- Test: `apps/api/plane/tests/unit/utils/test_estimate_accuracy.py`

**Interfaces:**

- Produces: `classify(estimate_type: str, estimate: Optional[Reading], spend: Optional[Reading]) -> str` in `estimate_accuracy.py`, one of `"without_estimate" | "without_spend" | "accurate" | "over" | "under"`.
- Produces in `estimate_readings.py`: `estimate_readings(project, estimate, issue_ids) -> dict[UUID, Reading]`, `spend_readings(project, estimate, issue_ids) -> dict[UUID, Reading]`, `rolled_up_parent_ids(project, estimate) -> set[UUID]` (empty unless the type is in `SUMMED_TYPES` and `estimate_rollup_enabled`).

- [ ] **Step 1: Failing test**

```python
@pytest.mark.parametrize(
    "estimate, spend, expected",
    [
        (None, _reading("3"), "without_estimate"),
        (_reading("3"), None, "without_spend"),
        (_reading("10"), _reading("12"), "accurate"),
        (_reading("10"), _reading("13"), "over"),
        (_reading("10"), _reading("7"), "under"),
    ],
)
def test_classify_one_item(estimate, spend, expected):
    assert classify("time", estimate, spend) == expected
```

(`_reading(text)` builds `Reading(label=text, amount=Decimal(text), key=None)`; reuse the file's helper if it has one.)

- [ ] **Step 2:** Run the unit file. Expected: FAIL, `classify` cannot be imported.
- [ ] **Step 3:** Add `classify` and make `build_estimate_accuracy` use it. Move `_number`, `_amount_reading`, `_point_reading`, `_estimate_readings`, `_spend_readings` and the parent rule from the view into `estimate_readings.py` unchanged apart from names.
- [ ] **Step 4:** Run the unit file and `plane/tests/contract/app/test_estimate_accuracy_app.py`. Expected: all pass.

### Task 2: Endpoint — access, flag, projects, summary, trend

**Files:**

- Create: `apps/api/plane/utils/company_dashboard.py`, `apps/api/plane/app/views/workspace/company_dashboard.py`, `apps/api/plane/billing/migrations/0032_register_company_dashboard_flag.py`
- Modify: `apps/api/plane/app/urls/user.py`, `apps/api/plane/app/views/__init__.py`, `apps/api/plane/billing/services/entitlements.py`, `apps/api/plane/billing/signals.py`
- Test: `apps/api/plane/tests/contract/app/test_company_dashboard_app.py`

**Interfaces:**

- Produces: `COMPANY_DASHBOARD_FLAG_CODE = "company_dashboard"`, `company_dashboard_rejection(workspace)` (message `"داشبورد شرکت در پلن این ورک‌اسپیس فعال نیست."`).
- Produces: `company_dashboard_scope(user) -> tuple[list[Workspace], list[Workspace]]` (covered, excluded by plan).
- Produces: `build_company_dashboard(user, workspaces: list[Workspace], days: int, now: datetime) -> dict` with keys `summary`, `trend`, `projects`, `members`, `columns` (`members` is `[]` and both columns `False` until Task 3).
- Produces: `GET /api/users/me/company-dashboard/?days=30|90&workspace=<slug>`:

```text
days                  int
workspaces            [{slug, name}]   every covered workspace, whatever ?workspace says
excluded_workspaces   [{slug, name}]
summary               {projects, open, delivered, overdue}
trend                 [{start: "YYYY-MM-DD", end: "YYYY-MM-DD", delivered}]   oldest first
projects              [{id, name, identifier, workspace_slug, is_member, progress, open, overdue, delivered,
                        accuracy: {measured, accurate_percent} | null}]
members               [{id, display_name, avatar_url, delivered, on_time, with_due_date, overdue,
                        logged_seconds, accuracy: {measured, accurate, over, under}}]
columns               {logged_time: bool, accuracy: bool}
```

Refusals: bad `days` 400; empty covered set or `workspace` outside it 403 — with the plan body (`code: "feature_not_in_plan"`) when the flag is the reason, else `{"error": "You don't have the required permissions."}`.

- [ ] **Step 1: Failing tests** (fixtures `project` and `states` as in `test_estimate_accuracy_app.py`, with states `started`, `completed`, `cancelled`)

```python
URL = "/api/users/me/company-dashboard/"


def _done(project, state, days_ago, **fields):
    issue = Issue.objects.create(name="done", project=project, state=state, **fields)
    # save() stamps completed_at with now, so it is moved afterwards
    Issue.objects.filter(pk=issue.pk).update(completed_at=timezone.now() - timedelta(days=days_ago))
    return issue


def _workspace(slug, viewer, role, is_active=True):
    owner = User.objects.create(email=f"{slug}@plane.so", username=slug)
    workspace = Workspace.objects.create(name=slug, slug=slug, owner=owner)
    WorkspaceMember.objects.create(workspace=workspace, member=owner, role=20)
    if role:
        WorkspaceMember.objects.create(workspace=workspace, member=viewer, role=role, is_active=is_active)
    project = Project.objects.create(name=f"{slug}-p", identifier=slug[:4].upper(), workspace=workspace)
    return workspace, project


@pytest.mark.django_db
def test_covers_only_administered_workspaces(session_client, create_user, project):
    _workspace("second", create_user, 20)
    _workspace("member-only", create_user, 15)
    _workspace("foreign", create_user, None)

    data = session_client.get(URL).data

    assert {w["slug"] for w in data["workspaces"]} == {"test-workspace", "second"}
    assert {p["workspace_slug"] for p in data["projects"]} == {"test-workspace", "second"}
    assert data["summary"]["projects"] == 2


@pytest.mark.django_db
@pytest.mark.parametrize("role, is_active", [(15, True), (5, True), (20, False)])
def test_refused_without_an_admin_role(session_client, create_user, role, is_active):
    _workspace("other", create_user, role, is_active)
    response = session_client.get(URL)
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "code" not in response.data


@pytest.mark.django_db
def test_signed_out_is_refused(api_client):
    assert api_client.get(URL).status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ["foreign", "member-only", "missing"])
def test_asking_for_a_workspace_outside_the_set_is_refused(session_client, create_user, project, slug):
    _workspace("foreign", create_user, None)
    _workspace("member-only", create_user, 15)
    assert session_client.get(URL, {"workspace": slug}).status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_one_workspace_can_be_picked(session_client, create_user, project):
    _workspace("second", create_user, 20)
    data = session_client.get(URL, {"workspace": "second"}).data
    assert [p["workspace_slug"] for p in data["projects"]] == ["second"]
    assert len(data["workspaces"]) == 2


@pytest.mark.django_db
def test_refused_when_the_plan_lacks_the_flag(session_client, project):
    Plan.objects.create(code="free", name="Free", is_active=True)
    FeatureFlag.objects.update_or_create(
        code="company_dashboard", defaults={"name": "c", "limit_type": "boolean", "is_active": True}
    )
    response = session_client.get(URL)
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["code"] == "feature_not_in_plan"


@pytest.mark.django_db
def test_names_a_workspace_left_out_by_its_plan(session_client, create_user, project, monkeypatch):
    _workspace("second", create_user, 20)
    monkeypatch.setattr(
        "plane.utils.company_dashboard.company_dashboard_rejection",
        lambda ws: {"error": "x", "code": "feature_not_in_plan"} if ws.slug == "second" else None,
    )
    data = session_client.get(URL).data
    assert data["excluded_workspaces"] == [{"slug": "second", "name": "second"}]
    assert [p["workspace_slug"] for p in data["projects"]] == ["test-workspace"]


@pytest.mark.django_db
@pytest.mark.parametrize("days", ["7", "abc"])
def test_only_30_or_90_days(session_client, project, days):
    assert session_client.get(URL, {"days": days}).status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_project_figures(session_client, project, states):
    yesterday = timezone.now().date() - timedelta(days=1)
    Issue.objects.create(name="late", project=project, state=states["started"], target_date=yesterday)
    stateless = Issue.objects.create(name="stateless", project=project)
    Issue.objects.filter(pk=stateless.pk).update(state=None)
    Issue.objects.create(name="dropped", project=project, state=states["cancelled"])
    _done(project, states["completed"], 29)
    _done(project, states["completed"], 30)
    archived = _done(project, states["completed"], 1)
    Issue.objects.filter(pk=archived.pk).update(archived_at=timezone.now())
    Issue.objects.create(name="draft", project=project, state=states["started"], is_draft=True)

    data = session_client.get(URL).data

    row = data["projects"][0]
    assert (row["open"], row["overdue"], row["delivered"], row["progress"]) == (2, 1, 2, 50)
    assert row["is_member"] is True
    assert data["summary"] == {"projects": 1, "open": 2, "delivered": 2, "overdue": 1}
    assert len(data["trend"]) == 5
    assert [week["delivered"] for week in data["trend"]] == [1, 0, 0, 0, 1]
    assert session_client.get(URL, {"days": 90}).data["summary"]["delivered"] == 3


@pytest.mark.django_db
def test_archived_project_and_empty_workspace(session_client, project):
    Project.objects.filter(pk=project.pk).update(archived_at=timezone.now())
    data = session_client.get(URL).data
    assert data["projects"] == []
    assert data["summary"] == {"projects": 0, "open": 0, "delivered": 0, "overdue": 0}


@pytest.mark.django_db
def test_days_follow_the_project_timezone(create_user, workspace, project, states):
    Project.objects.filter(pk=project.pk).update(timezone="Pacific/Auckland")
    Issue.objects.create(name="due", project=project, state=states["started"], target_date=date(2026, 3, 10))
    # 10 March 20:00 UTC is already 11 March in Auckland
    now = datetime(2026, 3, 10, 20, 0, tzinfo=dt_timezone.utc)
    assert build_company_dashboard(create_user, [workspace], 30, now)["summary"]["overdue"] == 1


@pytest.mark.django_db
def test_projects_are_ordered_by_overdue_then_progress(session_client, project, states):
    # a second project of the same workspace, with one overdue item
    other = Project.objects.create(name="Zed", identifier="ZED", workspace=project.workspace)
    state = State.objects.create(name="s", group="started", project=other, workspace=other.workspace)
    Issue.objects.create(name="late", project=other, state=state, target_date=date(2020, 1, 1))
    data = session_client.get(URL).data
    assert [p["name"] for p in data["projects"]] == ["Zed", project.name]
    assert data["projects"][0]["is_member"] is False
```

- [ ] **Step 2:** Run the file. Expected: FAIL (404 / import error).
- [ ] **Step 3:** Implement the migration (copy of 0031 with code `company_dashboard`, name `"داشبورد شرکت"`, depends on 0031), add the code to `DEFAULT_ON_FOR_NEW_PLANS`, the helper, `company_dashboard.py`, `CompanyDashboardEndpoint(BaseAPIView)` (default `IsAuthenticated`; the scope function is the authorization) and the route.
  - Group projects by their local "today" (at most three distinct dates exist at once) and run grouped queries per date; call `.order_by()` before `.values("project_id").annotate(...)` or the model's ordering splits the groups.
  - Open/overdue/progress: `Issue.issue_objects`, same rules as `project_dashboard_figures`. Delivered: `Issue.objects` without drafts and triage, so archived items count; dated by `completed_at` in the project timezone; `0 <= (today - day).days < days`.
  - Trend: bucket `(today - day).days // 7`, `ceil(days / 7)` buckets; labels from the viewer's own today (`user.user_timezone`).
  - Projects sorted by `(-overdue, progress, name.lower())`; `accuracy: None` until Task 3.
- [ ] **Step 4:** Run the file. Expected: all pass. Then `plane/billing/tests` and `plane/tests/unit/views`. Expected: only the known failure `test_guard_rejected_routes_match_the_reviewed_manifest` (fixed on another branch).
- [ ] **Step 5:** `docker exec plane-api-1 python manage.py migrate billing`. Expected: `0032 ... OK`.

### Task 3: Endpoint — member rows and estimate accuracy

**Files:**

- Modify: `apps/api/plane/utils/company_dashboard.py`
- Test: `apps/api/plane/tests/contract/app/test_company_dashboard_app.py`

**Interfaces:**

- Consumes: `classify`, `estimate_readings`, `spend_readings`, `rolled_up_parent_ids` (Task 1); `time_tracking_rejection`, `estimate_accuracy_rejection`, `estimate_spend_rejection`, `can_see_auto_cost`.
- Produces: filled `members`, `columns` and project `accuracy` as in Task 2's contract.

- [ ] **Step 1: Failing tests**

```python
def _member(workspace, name, role=15, **fields):
    user = User.objects.create(email=f"{name}@plane.so", username=name, display_name=name, **fields)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def _assign(issue, user):
    return IssueAssignee.objects.create(issue=issue, assignee=user, project=issue.project, workspace=issue.workspace)


def _log(issue, user, hours, days_ago=0, **flags):
    IssueWorklog.objects.create(
        issue=issue, user=user, duration_seconds=int(hours * 3600), project=issue.project,
        workspace=issue.workspace, start_time=timezone.now() - timedelta(days=days_ago),
        **{"is_running": False, "is_paused": False, **flags},
    )


def _rows(data):
    return {row["display_name"]: row for row in data["members"]}


@pytest.mark.django_db
def test_member_delivery(session_client, workspace, project, states):
    ali, sara = _member(workspace, "ali"), _member(workspace, "sara")
    _member(workspace, "bot", is_bot=True)
    today = timezone.now().date()
    on_time = _done(project, states["completed"], 2, target_date=today)
    late = _done(project, states["completed"], 2, target_date=today - timedelta(days=5))
    undated = _done(project, states["completed"], 2)
    open_late = Issue.objects.create(name="o", project=project, state=states["started"], target_date=date(2020, 1, 1))
    for issue in (on_time, late, undated, open_late):
        _assign(issue, ali)
    _assign(on_time, sara)
    removed = _assign(late, sara)
    IssueAssignee.objects.filter(pk=removed.pk).update(deleted_at=timezone.now())

    data = session_client.get(URL).data
    rows = _rows(data)

    assert "bot" not in rows
    assert (rows["ali"]["delivered"], rows["ali"]["on_time"], rows["ali"]["with_due_date"], rows["ali"]["overdue"]) == (3, 1, 2, 1)
    assert (rows["sara"]["delivered"], rows["sara"]["with_due_date"], rows["sara"]["overdue"]) == (1, 1, 0)
    assert data["summary"]["delivered"] == 3
    assert [r["display_name"] for r in data["members"]] == sorted((r["display_name"] for r in data["members"]), key=str.lower)


@pytest.mark.django_db
def test_logged_time_in_the_period(session_client, workspace, project, states):
    ali = _member(workspace, "ali")
    issue = Issue.objects.create(name="i", project=project, state=states["started"])
    _log(issue, ali, 2, days_ago=1)
    _log(issue, ali, 5, days_ago=40)
    _log(issue, ali, 9, is_running=True)
    _log(issue, ali, 9, is_paused=True)

    data = session_client.get(URL).data

    assert data["columns"]["logged_time"] is True
    assert _rows(data)["ali"]["logged_seconds"] == 7200


@pytest.mark.django_db
def test_a_person_in_two_workspaces_is_one_row(session_client, create_user, workspace, project, states):
    ali = _member(workspace, "ali")
    second, other = _workspace("second", create_user, 20)
    WorkspaceMember.objects.create(workspace=second, member=ali, role=15)
    done = State.objects.create(name="d", group="completed", project=other, workspace=second)
    _assign(_done(project, states["completed"], 1), ali)
    _assign(_done(other, done, 1), ali)

    rows = [r for r in session_client.get(URL).data["members"] if r["display_name"] == "ali"]

    assert [r["delivered"] for r in rows] == [2]


@pytest.mark.django_db
def test_accuracy_adds_verdicts_over_projects(session_client, workspace, project, states):
    ali = _member(workspace, "ali")
    points = Estimate.objects.create(name="points", type="points", last_used=True, project=project, workspace=workspace)
    Project.objects.filter(pk=project.pk).update(estimate=points)
    three, five = (
        EstimatePoint.objects.create(estimate=points, value=v, key=k, project=project, workspace=workspace)
        for k, v in ((1, "3"), (2, "5"))
    )
    for spent in (three, five):
        issue = _done(project, states["completed"], 1, estimate_point=three)
        IssueSpendValue.objects.create(
            issue=issue, estimate=points, estimate_point=spent, project=project, workspace=workspace
        )
        _assign(issue, ali)

    data = session_client.get(URL).data

    assert data["columns"]["accuracy"] is True
    assert data["projects"][0]["accuracy"] == {"measured": 2, "accurate_percent": 50}
    assert _rows(data)["ali"]["accuracy"] == {"measured": 2, "accurate": 1, "over": 1, "under": 0}


@pytest.mark.django_db
def test_cost_that_may_not_be_priced_has_no_accuracy(session_client, workspace, project, states, monkeypatch):
    cost = Estimate.objects.create(
        name="cost", type="cost", currency="USD", last_used=True, project=project, workspace=workspace
    )
    Project.objects.filter(pk=project.pk).update(estimate=cost)
    _done(project, states["completed"], 1)
    monkeypatch.setattr("plane.utils.company_dashboard.can_see_auto_cost", lambda user, project: False)

    assert session_client.get(URL).data["projects"][0]["accuracy"] is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "helper, column",
    [("time_tracking_rejection", "logged_time"), ("estimate_accuracy_rejection", "accuracy"),
     ("estimate_spend_rejection", "accuracy")],
)
def test_a_column_without_a_source_is_hidden(session_client, project, monkeypatch, helper, column):
    monkeypatch.setattr(f"plane.utils.company_dashboard.{helper}", lambda ws: {"code": "feature_not_in_plan"})
    assert session_client.get(URL).data["columns"][column] is False


@pytest.mark.django_db
def test_queries_do_not_grow_with_members(session_client, workspace, project, states, django_assert_max_num_queries):
    issue = _done(project, states["completed"], 1)
    _assign(issue, _member(workspace, "m0"))
    with CaptureQueriesContext(connection) as one:
        session_client.get(URL)
    for number in range(1, 6):
        _assign(issue, _member(workspace, f"m{number}"))
    with django_assert_max_num_queries(len(one)):
        session_client.get(URL)
```

(`django_assert_max_num_queries` is pytest-django's fixture; `CaptureQueriesContext` comes from `django.test.utils`, `connection` from `django.db`.)

- [ ] **Step 2:** Run the file. Expected: the new tests FAIL (`members` empty, columns False).
- [ ] **Step 3:** Implement.
  - Members: active, non-bot `WorkspaceMember`s of the selected workspaces, one per user, `select_related("member__avatar_asset")`; sorted by `display_name.lower()`; zeros when idle.
  - Assignees: `IssueAssignee` with `deleted_at__isnull=True`, one query for delivered and one for overdue ids.
  - Logged time: finished logs of the selected projects on non-deleted work items, dated by `start_time or created_at` in the project timezone.
  - Accuracy: only projects with a primary estimate (`project.estimate`) in a workspace passing both accuracy and spend checks, and for cost also `can_see_auto_cost`. Delivered items minus `rolled_up_parent_ids`; `classify` each; count `measured` verdicts per project and per assignee; percent rounded half up, `None` when nothing is measured.
  - A column is True when at least one selected workspace is a source.
- [ ] **Step 4:** Run the file, then the accuracy and project dashboard test files. Expected: all pass. `ruff check` and `ruff format --check` clean.

### Task 4: Web — service, helpers and view

**Files:**

- Create: `apps/web/components/company-dashboard/{service.ts,helpers.ts,view.tsx,helpers.test.ts,view.test.tsx}`
- Modify: `company_dashboard.*` keys in both locale folders (the namespace file that holds `project_dashboard`)

**Interfaces:**

- Produces: type `TCompanyDashboard` mirroring Task 2's contract; `CompanyDashboardService.retrieve(params: { days: 30 | 90; workspace?: string }): Promise<TCompanyDashboard>`, rejecting with `{ status: number, ...body }`.
- Produces: `percentOf(part: number, total: number): number | null`; `formatHours(seconds: number): string` (`"46h 30m"`, `"0h 0m"`); `sortRows<T>(rows: T[], value: (row: T) => number | string | null, direction: "asc" | "desc"): T[]` (copy; `null` last in both directions).
- Produces: `CompanyDashboardView({ data }: { data: TCompanyDashboard })`.

- [ ] **Step 1: Failing helper tests**

```ts
expect(percentOf(8, 10)).toBe(80);
expect(percentOf(1, 8)).toBe(13);
expect(percentOf(0, 0)).toBeNull();
expect(formatHours(167400)).toBe("46h 30m");
expect(formatHours(0)).toBe("0h 0m");
const rows = [{ v: 2 }, { v: null }, { v: 5 }];
expect(sortRows(rows, (r) => r.v, "desc").map((r) => r.v)).toEqual([5, 2, null]);
expect(sortRows(rows, (r) => r.v, "asc").map((r) => r.v)).toEqual([2, 5, null]);
expect(rows[0].v).toBe(2);
```

- [ ] **Step 2: Failing view tests** (translation mocked as in `project/dashboard/accuracy/view.test.tsx`), each one `it`:
  - shows the four summary numbers and one bar per trend week;
  - member rows keep the server's order, and clicking the "delivered" column header sorts them, clicking again reverses;
  - "on time" and accuracy show a dash when their total is 0, and the total when it is not;
  - `columns.logged_time: false` / `columns.accuracy: false` remove those columns from both tables;
  - a project name is a link to `/{workspace_slug}/projects/{id}/dashboard/` only when `is_member`;
  - `excluded_workspaces` shows the note with the names; `projects: []` shows the "no projects" text instead of the projects table;
  - the footnote is under the members table.
- [ ] **Step 3:** Run both files. Expected: FAIL, modules missing.
- [ ] **Step 4:** Implement. Cards and tables follow `components/project/dashboard/view.tsx`; each table scrolls inside its card; the trend is one series of bars (no legend, count readable on each bar, dates in its accessible label). Every column of the members table sorts: its header is a button, with `aria-sort` on the cell.
      Keys under `company_dashboard`: `menu, title, all_workspaces, days_30, days_90, projects, open, delivered, overdue, trend_title, project, workspace, progress, accuracy, members, member, on_time, logged_time, percent_of ("{percent}% of {total}"), over_under ("over {over}, under {under}"), footnote, excluded ("Not included because of their plan: {names}"), no_projects, admins_only, not_in_plan, error`.
- [ ] **Step 5:** Run both files, `tsc --noEmit`, oxlint, oxfmt. Expected: pass, 0 warnings.

### Task 5: Web — page, route and navigation

**Files:**

- Create: `apps/web/components/company-dashboard/{root.tsx,root.test.tsx}`, `apps/web/app/(all)/[workspaceSlug]/(projects)/dashboard/{layout.tsx,header.tsx,page.tsx}`, `apps/web/components/workspace/sidebar/sidebar-menu-items.test.tsx`
- Modify: `apps/web/app/routes/core.ts` (route `:workspaceSlug/dashboard`, next to Analytics), `packages/constants/src/workspace.ts`, `apps/web/components/workspace/sidebar/{sidebar-menu-items.tsx,sidebar-item.tsx,helper.tsx}`

**Interfaces:**

- Consumes: Task 4's service and view.
- Produces: `CompanyDashboardRoot()`; navigation item `WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS["company-dashboard"]` = `{ key: "company-dashboard", labelTranslationKey: "company_dashboard.menu", href: "/dashboard/", access: [EUserWorkspaceRoles.ADMIN], highlight: pathname === url }`, listed right after `home`.

- [ ] **Step 1: Failing tests**
  - root: asks for `{ days: 30 }` with no workspace first; picking 90 days asks `{ days: 90 }`; picking a workspace adds `workspace`; while loading shows a status; an error shows text and a retry that asks again; `{ status: 403 }` shows `admins_only` without retry; `{ status: 403, code: "feature_not_in_plan" }` shows `not_in_plan`; figures of the previous choice are not shown while the new one loads.
  - sidebar: the Dashboard link renders for a workspace admin with the flag allowed; not for a member; not when `useWorkspaceFeatureAccess(slug, "company_dashboard")` is `false` or loading.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. SWR key `["companyDashboard", days, workspace]` with `keepPreviousData` so the selectors stay, figures hidden while stale (same approach as `accuracy/section.tsx`); no retry on 403. Header like `teams/header.tsx`. In `sidebar-menu-items.tsx` drop the item unless the flag is allowed; add `"company-dashboard"` to `staticItems`; icon `AnalyticsOutline`.
- [ ] **Step 4:** `pnpm --filter @plane/constants build`, `pnpm --filter @plane/i18n build`; run `npx vitest run` (whole web suite), `tsc --noEmit`, oxlint on touched files. Expected: all pass, 0 errors.
- [ ] **Step 5: Browser** on `localhost:3000/test/dashboard/`: real data (summary matches a database count); the filled state with page-only mocked responses at desktop width, 375px and RTL, no horizontal page scroll; reload afterwards to drop the mock; console shows no new errors.
