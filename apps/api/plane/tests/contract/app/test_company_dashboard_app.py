# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The company dashboard: figures over the workspaces the viewer administers."""

from datetime import date, datetime, timedelta
from datetime import timezone as dt_timezone

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status

from plane.billing.models import FeatureFlag, Plan
from plane.db.models import (
    Estimate,
    EstimatePoint,
    Issue,
    IssueAssignee,
    IssueSpendValue,
    IssueWorklog,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.utils.company_dashboard import build_company_dashboard

URL = "/api/users/me/company-dashboard/"


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Alpha", identifier="ALP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def states(project):
    return {
        group: State.objects.create(name=group, group=group, project=project, workspace=project.workspace)
        for group in ("started", "completed", "cancelled")
    }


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
    # the plan exists first, so the default grant signal does not grant the new flag by itself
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
def test_a_locked_workspace_is_neither_read_nor_named(session_client, create_user, workspace, project, settings):
    # Gate on: the viewer's own workspace is in trial, the admin's other workspace is locked.
    # No company_dashboard flag row exists, so the plan check alone would let it through.
    settings.WORKSPACE_ACCESS_GATE_ENABLED = True
    Plan.objects.create(code="free", name="Free", max_seats=10, is_active=True)
    Workspace.objects.filter(pk=workspace.pk).update(trial_started_at=timezone.now())
    locked, _ = _workspace("locked", create_user, 20)
    Workspace.objects.filter(pk=locked.pk).update(trial_started_at=timezone.now() - timedelta(days=30))

    data = session_client.get(URL).data

    assert [w["slug"] for w in data["workspaces"]] == ["test-workspace"]
    assert data["excluded_workspaces"] == []
    assert {p["workspace_slug"] for p in data["projects"]} == {"test-workspace"}
    assert session_client.get(URL, {"workspace": "locked"}).status_code == status.HTTP_403_FORBIDDEN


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
    assert [week["delivered"] for week in data["trend"]] == [1, 0, 0, 0, 1]
    assert session_client.get(URL, {"days": 90}).data["summary"]["delivered"] == 3


@pytest.mark.django_db
def test_archived_project_is_not_counted(session_client, project):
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
    other = Project.objects.create(name="Zed", identifier="ZED", workspace=project.workspace)
    state = State.objects.create(name="s", group="started", project=other, workspace=other.workspace)
    Issue.objects.create(name="late", project=other, state=state, target_date=date(2020, 1, 1))

    data = session_client.get(URL).data

    assert [p["name"] for p in data["projects"]] == ["Zed", project.name]
    assert data["projects"][0]["is_member"] is False


def _member(workspace, name, role=15, **fields):
    user = User.objects.create(email=f"{name}@plane.so", username=name, display_name=name, **fields)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def _assign(issue, user):
    return IssueAssignee.objects.create(issue=issue, assignee=user, project=issue.project, workspace=issue.workspace)


def _log(issue, user, hours, days_ago=0, **flags):
    IssueWorklog.objects.create(
        issue=issue,
        user=user,
        duration_seconds=int(hours * 3600),
        project=issue.project,
        workspace=issue.workspace,
        start_time=timezone.now() - timedelta(days=days_ago),
        **{"is_running": False, "is_paused": False, **flags},
    )


def _estimate(project, kind, **fields):
    estimate = Estimate.objects.create(
        name=kind, type=kind, last_used=True, project=project, workspace=project.workspace, **fields
    )
    Project.objects.filter(pk=project.pk).update(estimate=estimate)
    return estimate


def _point(estimate, value, key):
    return EstimatePoint.objects.create(
        estimate=estimate, value=value, key=key, project=estimate.project, workspace=estimate.workspace
    )


def _rows(data):
    return {row["display_name"]: row for row in data["members"]}


@pytest.mark.django_db
def test_member_delivery(session_client, workspace, project, states):
    ali, sara = _member(workspace, "ali"), _member(workspace, "sara")
    _member(workspace, "robot", is_bot=True)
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

    assert "robot" not in rows
    assert [rows["ali"][key] for key in ("delivered", "on_time", "with_due_date", "overdue")] == [3, 1, 2, 1]
    assert [rows["sara"][key] for key in ("delivered", "on_time", "with_due_date", "overdue")] == [1, 1, 1, 0]
    assert data["summary"]["delivered"] == 3
    names = [row["display_name"] for row in data["members"]]
    assert names == sorted(names, key=str.lower)


@pytest.mark.django_db
def test_logged_time_in_the_period(session_client, workspace, project, states):
    ali = _member(workspace, "ali")
    issue = Issue.objects.create(name="i", project=project, state=states["started"])
    _log(issue, ali, 2, days_ago=1)
    _log(issue, ali, 5, days_ago=40)
    _log(issue, ali, 9, is_running=True)
    _log(issue, ali, 9, is_paused=True)
    _log(Issue.objects.create(name="draft", project=project, state=states["started"], is_draft=True), ali, 9)

    data = session_client.get(URL).data

    assert data["columns"]["logged_time"] is True
    assert _rows(data)["ali"]["logged_seconds"] == 7200


@pytest.mark.django_db
def test_time_that_cannot_be_logged_is_unknown_not_zero(
    session_client, create_user, workspace, project, states, monkeypatch
):
    ali, sara = _member(workspace, "ali"), _member(workspace, "reza")
    second, _ = _workspace("second", create_user, 20)
    both = _member(second, "both")
    WorkspaceMember.objects.create(workspace=workspace, member=both, role=15)
    only_second = _member(second, "sara")
    monkeypatch.setattr(
        "plane.utils.company_dashboard.time_tracking_rejection",
        lambda ws: {"code": "feature_not_in_plan"} if ws.slug == "second" else None,
    )
    _log(Issue.objects.create(name="i", project=project, state=states["started"]), ali, 1)

    rows = _rows(session_client.get(URL).data)

    assert rows[only_second.display_name]["logged_seconds"] is None
    # nothing logged where logging is possible is a real zero
    assert [rows[name]["logged_seconds"] for name in ("ali", sara.display_name, both.display_name)] == [3600, 0, 0]


@pytest.mark.django_db
def test_a_person_in_two_workspaces_is_one_row(session_client, create_user, workspace, project, states):
    ali = _member(workspace, "ali")
    second, other = _workspace("second", create_user, 20)
    WorkspaceMember.objects.create(workspace=second, member=ali, role=15)
    done = State.objects.create(name="d", group="completed", project=other, workspace=second)
    _assign(_done(project, states["completed"], 1), ali)
    _assign(_done(other, done, 1), ali)

    rows = [row for row in session_client.get(URL).data["members"] if row["display_name"] == "ali"]

    assert [row["delivered"] for row in rows] == [2]


@pytest.mark.django_db
def test_accuracy_adds_verdicts(session_client, workspace, project, states):
    ali = _member(workspace, "ali")
    points = _estimate(project, "points")
    three, five = _point(points, "3", 1), _point(points, "5", 2)
    issues = []
    for spent in (three, five):
        issue = _done(project, states["completed"], 1, estimate_point=three)
        IssueSpendValue.objects.create(
            issue=issue, estimate=points, estimate_point=spent, project=project, workspace=workspace
        )
        _assign(issue, ali)
        issues.append(issue)
    # archived work was still delivered, with its estimate
    Issue.objects.filter(pk=issues[0].pk).update(archived_at=timezone.now())

    data = session_client.get(URL).data

    assert data["columns"]["accuracy"] is True
    assert data["projects"][0]["accuracy"] == {"measured": 2, "accurate_percent": 50}
    assert _rows(data)["ali"]["accuracy"] == {"measured": 2, "accurate": 1, "over": 1, "under": 0}


@pytest.mark.django_db
def test_cost_that_may_not_be_priced_has_no_accuracy(session_client, project, states, monkeypatch):
    _estimate(project, "cost", currency="USD")
    _done(project, states["completed"], 1)
    monkeypatch.setattr("plane.utils.company_dashboard.can_see_auto_cost", lambda user, project: False)

    assert session_client.get(URL).data["projects"][0]["accuracy"] is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "helper, column",
    [
        ("time_tracking_rejection", "logged_time"),
        ("estimate_accuracy_rejection", "accuracy"),
        ("estimate_spend_rejection", "accuracy"),
    ],
)
def test_a_column_without_a_source_is_hidden(session_client, workspace, project, states, monkeypatch, helper, column):
    ali = _member(workspace, "ali")
    _estimate(project, "points")
    issue = _done(project, states["completed"], 1)
    _log(issue, ali, 2)
    monkeypatch.setattr(f"plane.utils.company_dashboard.{helper}", lambda ws: {"code": "feature_not_in_plan"})

    data = session_client.get(URL).data

    assert data["columns"][column] is False
    if column == "accuracy":
        assert data["projects"][0]["accuracy"] is None
    else:
        assert _rows(data)["ali"]["logged_seconds"] is None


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


def _open(project, state, **fields):
    return Issue.objects.create(name="open", project=project, state=state, **fields)


def _days_ago(days):
    return timezone.now().date() - timedelta(days=days)


@pytest.mark.django_db
def test_created_per_week(session_client, project, states):
    triage = State.objects.create(name="triage", group="triage", project=project, workspace=project.workspace)
    _open(project, states["started"])
    _open(project, states["started"], archived_at=timezone.now().date())
    _open(project, states["cancelled"])
    _open(project, states["started"], is_draft=True)
    _open(project, triage)
    older = _open(project, states["started"])
    Issue.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(days=8))

    data = session_client.get(URL).data

    assert [week["created"] for week in data["trend"]][-2:] == [1, 2]


@pytest.mark.django_db
def test_overdue_age_edges(session_client, project, states):
    for days in (0, 1, 7, 8, 30, 31):
        _open(project, states["started"], target_date=_days_ago(days))
    _done(project, states["completed"], 1, target_date=_days_ago(10))

    data = session_client.get(URL).data

    assert data["overdue_age"] == {"week": 2, "month": 2, "older": 1}
    assert data["summary"]["overdue"] == 5


@pytest.mark.django_db
def test_planning_health(session_client, workspace, project, states):
    estimate = _estimate(project, "points")
    ali = _member(workspace, "ali")
    ProjectMember.objects.create(project=project, member=ali, workspace=workspace, role=15)
    full = _open(project, states["started"], target_date=_days_ago(-3), estimate_point=_point(estimate, "3", 1))
    _assign(full, ali)
    _open(project, states["started"])
    removed = _assign(_open(project, states["started"]), ali)
    IssueAssignee.objects.filter(pk=removed.pk).update(deleted_at=timezone.now())
    stateless = _open(project, states["started"])
    # save() fills in a state, so it is cleared afterwards
    Issue.objects.filter(pk=stateless.pk).update(state=None)
    _done(project, states["completed"], 1)

    assert session_client.get(URL).data["planning"] == {
        "open": 4,
        "without_assignee": 3,
        "without_due_date": 3,
        "estimable": 4,
        "without_estimate": 3,
    }


@pytest.mark.django_db
def test_planning_counts_the_work_of_people_who_left_as_unassigned(session_client, workspace, project, states):
    ali, sara = _member(workspace, "ali"), _member(workspace, "sara")
    for user in (ali, sara):
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=15)
    _assign(_open(project, states["started"]), sara)
    shared = _open(project, states["started"])
    _assign(shared, sara)
    _assign(shared, ali)
    # removing a member only deactivates the membership; the assignment rows stay
    ProjectMember.objects.filter(project=project, member=sara).update(is_active=False)

    assert session_client.get(URL).data["planning"]["without_assignee"] == 1


@pytest.mark.django_db
def test_planning_without_an_estimate_attribute(session_client, project, states):
    _open(project, states["started"])

    planning = session_client.get(URL).data["planning"]

    assert (planning["open"], planning["estimable"], planning["without_estimate"]) == (1, 0, 0)


@pytest.mark.django_db
def test_planning_leaves_out_rolled_up_parents(session_client, project, states):
    _estimate(project, "time")
    parent = _open(project, states["started"])
    _open(project, states["started"], parent=parent)

    assert session_client.get(URL).data["planning"]["estimable"] == 1


def _modules_on(project):
    Project.objects.filter(pk=project.pk).update(module_view=True)


def _module(project, name, due_in=None, items=(), **fields):
    """A module due ``due_in`` days from today, holding the given work items."""
    target = None if due_in is None else timezone.now().date() + timedelta(days=due_in)
    module = Module.objects.create(
        name=name, project=project, workspace=project.workspace, target_date=target, **fields
    )
    for issue in items:
        ModuleIssue.objects.create(module=module, issue=issue, project=project, workspace=project.workspace)
    return module


def _risk(session_client):
    return session_client.get(URL).data["modules"]


@pytest.mark.django_db
def test_a_module_holds_the_work_of_its_child_modules(session_client, project, states):
    _modules_on(project)
    epic = _module(project, "epic", -3, level="epic")
    _module(project, "feature", -1, [_open(project, states["started"]), _open(project, states["started"])], parent=epic)

    rows = _risk(session_client)["items"]

    assert [(row["name"], row["open"], row["verdict"], row["days"]) for row in rows] == [
        ("epic", 2, "late", 3),
        ("feature", 2, "late", 1),
    ]


@pytest.mark.django_db
def test_modules_that_are_not_judged(session_client, project, states):
    _modules_on(project)
    item = _open(project, states["started"])
    _module(project, "archived", -1, [item], archived_at=timezone.now())
    _module(project, "completed", -1, [item], status="completed")
    _module(project, "cancelled", -1, [item], status="cancelled")
    for identifier, fields in (("OFF", {"module_view": False}), ("OLD", {"archived_at": timezone.now()})):
        other = Project.objects.create(name=identifier, identifier=identifier, workspace=project.workspace)
        Project.objects.filter(pk=other.pk).update(**{"module_view": True, **fields})
        state = State.objects.create(name="s", group="started", project=other, workspace=other.workspace)
        _module(other, identifier, -1, [_open(other, state)])

    assert _risk(session_client) == {"items": [], "total": 0, "dated": 0, "undated": 0}


@pytest.mark.django_db
def test_paused_is_judged_and_undated_modules_are_counted(session_client, project, states):
    _modules_on(project)
    _module(project, "paused", -2, [_open(project, states["started"])], status="paused")
    _module(project, "no date")
    _module(project, "empty", -2)

    risk = _risk(session_client)

    assert [row["name"] for row in risk["items"]] == ["paused"]
    assert (risk["total"], risk["dated"], risk["undated"]) == (1, 2, 1)


@pytest.mark.django_db
def test_worst_modules_come_first(session_client, project, states):
    _modules_on(project)
    one = [_open(project, states["started"])]
    slow = [_open(project, states["started"]) for _ in range(5)] + [_done(project, states["completed"], 1)]
    _module(project, "silent", 5, one)
    _module(project, "slow", 3, slow)
    _module(project, "late a little", -2, one)
    _module(project, "late a lot", -10, one)

    rows = _risk(session_client)["items"]

    assert [(row["name"], row["verdict"]) for row in rows] == [
        ("late a lot", "late"),
        ("late a little", "late"),
        ("slow", "over_pace"),
        ("silent", "nothing_delivered"),
    ]


@pytest.mark.django_db
def test_only_ten_modules_are_listed(session_client, project, states):
    _modules_on(project)
    item = _open(project, states["started"])
    for number in range(12):
        _module(project, f"m{number}", -1, [item])

    risk = _risk(session_client)

    assert (len(risk["items"]), risk["total"]) == (10, 12)


@pytest.mark.django_db
def test_modules_follow_access(session_client, create_user, project, states):
    _, joined_not = _workspace("second", create_user, 20)
    _, foreign = _workspace("foreign", create_user, None)
    for target, name in ((joined_not, "theirs"), (foreign, "foreign")):
        _modules_on(target)
        state = State.objects.create(name="s", group="started", project=target, workspace=target.workspace)
        _module(target, name, -1, [_open(target, state)])
    _modules_on(project)
    _module(project, "mine", -2, [_open(project, states["started"])])

    rows = _risk(session_client)["items"]

    assert [(row["name"], row["is_member"], row["workspace_slug"]) for row in rows] == [
        ("mine", True, "test-workspace"),
        ("theirs", False, "second"),
    ]
