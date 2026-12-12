# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The team dashboard: the work of each team and member over a chosen date range."""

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
    IssueEstimateValue,
    IssueSpendValue,
    IssueWorklog,
    MemberHourlyRate,
    Project,
    ProjectMember,
    State,
    Team,
    TeamMember,
    User,
    WorkspaceMember,
)

START, END = date(2026, 3, 1), date(2026, 3, 31)


def _url(workspace):
    return f"/api/workspaces/{workspace.slug}/team-dashboard/"


def _moment(day, hour=12):
    return datetime(2026, 3, 1, hour, tzinfo=dt_timezone.utc) + timedelta(days=(day - START).days)


def _person(workspace, name, role=15, **membership):
    user = User.objects.create(email=f"{name}@plane.so", username=name, display_name=name)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role, **membership)
    return user


def _team(workspace, name, *members):
    team = Team.objects.create(workspace=workspace, name=name)
    for member in members:
        TeamMember.objects.create(team=team, member=member)
    return team


def _project(workspace, owner, identifier="ALP", **fields):
    project = Project.objects.create(name=identifier, identifier=identifier, workspace=workspace, **fields)
    ProjectMember.objects.create(project=project, member=owner, workspace=workspace, role=20)
    return project


def _state(project, group):
    state, _ = State.objects.get_or_create(
        name=group, project=project, workspace=project.workspace, defaults={"group": group}
    )
    return state


def _item(project, *assignees, done=None, group=None, created=None, **fields):
    group = group or ("completed" if done else "started")
    issue = Issue.objects.create(name="item", project=project, state=_state(project, group), **fields)
    # save() stamps the dates, so they are moved afterwards
    moved = {"created_at": created or _moment(date(2026, 1, 5))}
    if done:
        moved["completed_at"] = done if isinstance(done, datetime) else _moment(done)
    Issue.objects.filter(pk=issue.pk).update(**moved)
    for user in assignees:
        IssueAssignee.objects.create(issue=issue, assignee=user, project=project, workspace=project.workspace)
    return issue


def _log(issue, user, day, seconds):
    return IssueWorklog.objects.create(
        issue=issue,
        user=user,
        project=issue.project,
        workspace=issue.project.workspace,
        start_time=_moment(day),
        duration_seconds=seconds,
    )


def _estimate(project, type, values, name=None, primary=False, **fields):
    estimate = Estimate.objects.create(
        name=name or type, type=type, project=project, workspace=project.workspace, last_used=True, **fields
    )
    points = {
        value: EstimatePoint.objects.create(
            estimate=estimate, key=key, value=value, project=project, workspace=project.workspace
        )
        for key, value in enumerate(values)
    }
    if primary:
        Project.objects.filter(pk=project.pk).update(estimate=estimate)
        project.estimate = estimate
    return estimate, points


def _value(model, issue, estimate, **fields):
    model.objects.create(
        issue=issue, estimate=estimate, project=issue.project, workspace=issue.project.workspace, **fields
    )


@pytest.fixture
def sara(db, workspace):
    return _person(workspace, "sara")


@pytest.fixture
def ali(db, workspace):
    return _person(workspace, "ali")


@pytest.fixture
def project(db, workspace, create_user):
    return _project(workspace, create_user)


def _report(client, workspace, start=START, end=END):
    response = client.get(_url(workspace), {"from": start.isoformat(), "to": end.isoformat()})
    assert response.status_code == status.HTTP_200_OK, response.data
    return response.data


def _team_figures(data, name):
    return next(team for team in data["teams"] if team["name"] == name)["figures"]


def _member_figures(data, name):
    return next(member for member in data["members"] if member["display_name"] == name)["figures"]


# access


@pytest.mark.django_db
@pytest.mark.parametrize("role", [15, 5])
def test_only_workspace_admins_see_it(api_client, workspace, role):
    user = _person(workspace, "someone", role=role)
    api_client.force_authenticate(user=user)

    assert api_client.get(_url(workspace)).status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
@pytest.mark.parametrize("code", ["teams", "team_dashboard"])
def test_either_flag_can_leave_it_out(session_client, workspace, code):
    # the plan exists first, so the default grant signal does not grant the flag by itself
    Plan.objects.create(code="free", name="Free", is_active=True)
    FeatureFlag.objects.update_or_create(code=code, defaults={"name": code, "limit_type": "boolean", "is_active": True})

    response = session_client.get(_url(workspace))

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["code"] == "feature_not_in_plan"


@pytest.mark.django_db
def test_the_default_range_is_the_last_thirty_days(session_client, workspace):
    data = session_client.get(_url(workspace)).data

    today = timezone.now().date()
    assert data["to"] == today.isoformat()
    assert data["from"] == (today - timedelta(days=29)).isoformat()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params",
    [
        {"from": "soon", "to": "2026-03-31"},
        {"from": "2026-03-31", "to": "2026-03-01"},
        {"from": "2025-01-01", "to": "2026-03-01"},
        {"from": "2026-03-01"},
    ],
)
def test_a_bad_range_is_refused(session_client, workspace, params):
    assert session_client.get(_url(workspace), params).status_code == status.HTTP_400_BAD_REQUEST


# tasks


@pytest.mark.django_db
def test_delivered_counts_both_ends_of_the_range_in_the_project_timezone(session_client, workspace, project, sara):
    _team(workspace, "A", sara)
    tehran = _project(workspace, sara, "TEH", timezone="Asia/Tehran")
    _item(project, sara, done=START)
    _item(project, sara, done=END)
    _item(project, sara, done=END + timedelta(days=1))
    _item(project, sara, done=START - timedelta(days=1))
    # 22:00 UTC on 28 February is already 1 March in Tehran
    _item(tehran, sara, done=_moment(START - timedelta(days=1), hour=22))
    # and 22:00 UTC on 31 March is April there
    _item(tehran, sara, done=_moment(END, hour=22))

    assert _team_figures(_report(session_client, workspace), "A")["delivered"] == 3


@pytest.mark.django_db
def test_a_range_of_one_day_works(session_client, workspace, project, sara):
    _team(workspace, "A", sara)
    _item(project, sara, done=START)

    assert _team_figures(_report(session_client, workspace, START, START), "A")["delivered"] == 1


@pytest.mark.django_db
def test_on_time_is_counted_over_the_items_that_had_a_due_date(session_client, workspace, project, sara):
    _team(workspace, "A", sara)
    _item(project, sara, done=date(2026, 3, 10), target_date=date(2026, 3, 10))
    _item(project, sara, done=date(2026, 3, 11), target_date=date(2026, 3, 10))
    _item(project, sara, done=date(2026, 3, 11))

    figures = _team_figures(_report(session_client, workspace), "A")

    assert (figures["delivered"], figures["with_due_date"], figures["on_time"]) == (3, 2, 1)


@pytest.mark.django_db
def test_overdue_is_what_was_late_at_the_end_of_the_range(session_client, workspace, project, sara):
    _team(workspace, "A", sara)
    due = date(2026, 3, 20)
    _item(project, sara, target_date=due)  # still open: overdue
    _item(project, sara, done=date(2026, 4, 5), target_date=due)  # finished after the range: overdue then
    _item(project, sara, done=date(2026, 3, 25), target_date=due)  # finished inside it
    _item(project, sara, group="cancelled", target_date=due)
    _item(project, sara, target_date=END)  # due on the last day, not past it
    _item(project, sara, target_date=due, created=_moment(date(2026, 4, 2)))  # did not exist yet

    assert _team_figures(_report(session_client, workspace), "A")["overdue"] == 2


@pytest.mark.django_db
def test_a_range_ending_in_the_future_counts_only_what_is_late_today(session_client, workspace, project, sara):
    _team(workspace, "A", sara)
    today = timezone.now().date()
    _item(project, sara, target_date=today - timedelta(days=1))
    _item(project, sara, target_date=today + timedelta(days=3))

    data = _report(session_client, workspace, today - timedelta(days=5), today + timedelta(days=20))

    assert _team_figures(data, "A")["overdue"] == 1


@pytest.mark.django_db
def test_logged_time_is_the_members_own_logs_started_in_the_range(session_client, workspace, project, sara, ali):
    _team(workspace, "A", sara)
    issue = _item(project, ali)
    _log(issue, sara, date(2026, 3, 5), 3600)
    _log(issue, sara, date(2026, 4, 5), 7200)
    _log(issue, ali, date(2026, 3, 5), 7200)

    data = _report(session_client, workspace)

    assert _team_figures(data, "A")["logged_seconds"] == 3600
    assert data["logged_time"] is True


@pytest.mark.django_db
def test_a_shared_item_counts_once_for_the_team_and_once_for_each_assignee(
    session_client, workspace, project, sara, ali
):
    _team(workspace, "A", sara, ali)
    _team(workspace, "B", sara)
    _item(project, sara, ali, done=date(2026, 3, 5))

    data = _report(session_client, workspace)

    assert _team_figures(data, "A")["delivered"] == 1
    assert _team_figures(data, "B")["delivered"] == 1
    assert _member_figures(data, "sara")["delivered"] == 1
    assert _member_figures(data, "ali")["delivered"] == 1


@pytest.mark.django_db
def test_a_member_who_left_the_workspace_is_not_counted(session_client, workspace, project, sara):
    gone = _person(workspace, "gone", is_active=False)
    _team(workspace, "A", sara, gone)
    _team(workspace, "Empty")
    _item(project, gone, done=date(2026, 3, 5))

    data = _report(session_client, workspace)

    assert [team["name"] for team in data["teams"]] == ["A", "Empty"]
    assert data["teams"][0]["member_ids"] == [str(sara.id)]
    assert _team_figures(data, "A")["delivered"] == 0
    assert _team_figures(data, "Empty")["delivered"] == 0
    assert [member["display_name"] for member in data["members"]] == ["sara"]


@pytest.mark.django_db
def test_archived_projects_are_left_out(session_client, workspace, sara, create_user):
    _team(workspace, "A", sara)
    old = _project(workspace, create_user, "OLD", archived_at=timezone.now())
    _item(old, sara, done=date(2026, 3, 5))

    assert _team_figures(_report(session_client, workspace), "A")["delivered"] == 0


# estimates


@pytest.mark.django_db
def test_points_sum_the_items_that_have_both_estimate_and_spend(session_client, workspace, project, sara, ali):
    _team(workspace, "A", sara, ali)
    estimate, points = _estimate(project, "points", ["3", "5", "8"], primary=True)
    both = _item(project, sara, ali, done=date(2026, 3, 5), estimate_point=points["3"])
    _value(IssueSpendValue, both, estimate, estimate_point=points["5"])
    _item(project, sara, done=date(2026, 3, 6), estimate_point=points["8"])  # no spend
    only_spend = _item(project, sara, done=date(2026, 3, 7))
    _value(IssueSpendValue, only_spend, estimate, estimate_point=points["8"])

    data = _report(session_client, workspace)

    assert data["views"]["points"] == "ok"
    assert _team_figures(data, "A")["points"] == {"estimated": 3.0, "spent": 5.0, "measured": 1}
    assert _member_figures(data, "ali")["points"] == {"estimated": 3.0, "spent": 5.0, "measured": 1}


@pytest.mark.django_db
def test_a_time_estimate_in_days_is_read_in_hours_even_when_not_primary(session_client, workspace, project, sara):
    _team(workspace, "A", sara)
    estimate, points = _estimate(project, "time", ["1", "2"], time_unit="day")
    issue = _item(project, sara, done=date(2026, 3, 5))
    _value(IssueEstimateValue, issue, estimate, estimate_point=points["1"])
    _log(issue, sara, date(2026, 3, 4), 12 * 3600)

    figures = _team_figures(_report(session_client, workspace), "A")

    assert figures["time"] == {"estimated": 24.0, "spent": 12.0, "measured": 1}


@pytest.mark.django_db
def test_a_rolled_up_parent_is_left_out(session_client, workspace, project, sara):
    _team(workspace, "A", sara)
    estimate, points = _estimate(project, "points", ["3", "8"], primary=True)
    parent = _item(project, sara, done=date(2026, 3, 5), estimate_point=points["8"])
    child = _item(project, sara, done=date(2026, 3, 5), estimate_point=points["3"], parent=parent)
    for issue in (parent, child):
        _value(IssueSpendValue, issue, estimate, estimate_point=points["3"])

    figures = _team_figures(_report(session_client, workspace), "A")

    assert figures["delivered"] == 2
    assert figures["points"] == {"estimated": 3.0, "spent": 3.0, "measured": 1}


def _priced_project(workspace, owner, identifier, currency, member):
    project = _project(workspace, owner, identifier)
    _, points = _estimate(project, "cost", ["100"], primary=True, currency=currency)
    issue = _item(project, member, done=date(2026, 3, 5), estimate_point=points["100"])
    _log(issue, member, date(2026, 3, 4), 3600)
    return project


@pytest.mark.django_db
def test_cost_is_kept_apart_per_currency(session_client, workspace, create_user, sara, ali):
    _team(workspace, "A", sara, ali)
    for member, currency, amount in ((sara, "IRR", "40"), (ali, "USD", "7")):
        MemberHourlyRate.objects.create(
            workspace=workspace, member=member, amount=amount, currency=currency, effective_from=date(2026, 1, 1)
        )
    _priced_project(workspace, create_user, "ONE", "IRR", sara)
    _priced_project(workspace, create_user, "TWO", "USD", ali)
    # sara's rate is not in dollars, so this one cannot be priced
    _priced_project(workspace, create_user, "THR", "USD", sara)

    data = _report(session_client, workspace)

    assert data["views"]["cost"] == "ok"
    assert _team_figures(data, "A")["cost"] == [
        {"currency": "IRR", "estimated": 100.0, "spent": 40.0, "measured": 1},
        {"currency": "USD", "estimated": 100.0, "spent": 7.0, "measured": 1},
    ]


@pytest.mark.django_db
def test_cost_is_not_shown_when_the_plan_hides_rates(session_client, workspace, create_user, sara, monkeypatch):
    _team(workspace, "A", sara)
    MemberHourlyRate.objects.create(
        workspace=workspace, member=sara, amount="40", currency="IRR", effective_from=date(2026, 1, 1)
    )
    _priced_project(workspace, create_user, "ONE", "IRR", sara)
    monkeypatch.setattr("plane.utils.team_dashboard.can_see_auto_cost", lambda user, project: False)

    data = _report(session_client, workspace)

    assert data["views"]["cost"] == "not_available"
    assert _team_figures(data, "A")["cost"] == []


@pytest.mark.django_db
def test_categories_with_the_same_name_are_added_together(session_client, workspace, create_user, project, sara):
    _team(workspace, "A", sara)
    other = _project(workspace, create_user, "TWO")
    for each, values in ((project, ["Bug", "Feature"]), (other, ["Bug"])):
        estimate, points = _estimate(each, "categories", values)
        issue = _item(each, sara, done=date(2026, 3, 5))
        _value(IssueEstimateValue, issue, estimate, estimate_point=points["Bug"])

    data = _report(session_client, workspace)

    assert data["views"]["categories"] == "ok"
    assert data["category_values"] == ["Bug"]
    assert _team_figures(data, "A")["categories"] == {"Bug": 2}


@pytest.mark.django_db
def test_views_no_project_uses_say_so(session_client, workspace, project, sara):
    _team(workspace, "A", sara)

    data = _report(session_client, workspace)

    assert data["views"] == {
        "points": "no_attribute",
        "time": "no_attribute",
        "cost": "no_attribute",
        "categories": "no_attribute",
    }


@pytest.mark.django_db
def test_queries_do_not_grow_with_members_or_items(session_client, workspace, project, sara):
    team = _team(workspace, "A", sara)
    estimate, points = _estimate(project, "points", ["3"], primary=True)

    def count():
        with CaptureQueriesContext(connection) as queries:
            _report(session_client, workspace)
        return len(queries)

    def add(name):
        member = _person(workspace, name)
        TeamMember.objects.create(team=team, member=member)
        issue = _item(project, member, done=date(2026, 3, 5), estimate_point=points["3"])
        _value(IssueSpendValue, issue, estimate, estimate_point=points["3"])
        _log(issue, member, date(2026, 3, 4), 60)

    add("first")
    few = count()
    for index in range(4):
        add(f"more{index}")

    assert count() <= few


# the figures of everyone together, which the charts draw


@pytest.mark.django_db
def test_overall_counts_shared_work_once(session_client, workspace, project, sara, ali):
    _team(workspace, "A", sara)
    _team(workspace, "B", ali)
    category, values = _estimate(project, "categories", ["Bug", "Feature"])
    shared = _item(project, sara, ali, done=date(2026, 3, 10))
    own = _item(project, sara, done=date(2026, 3, 11))
    _value(IssueEstimateValue, shared, category, estimate_point=values["Bug"])
    _value(IssueEstimateValue, own, category, estimate_point=values["Feature"])

    data = _report(session_client, workspace)

    assert data["overall"]["delivered"] == 2
    assert [_team_figures(data, name)["delivered"] for name in ("A", "B")] == [2, 1]
    assert data["overall"]["categories"] == {"Bug": 1, "Feature": 1}


@pytest.mark.django_db
def test_weeks_are_counted_back_from_the_end_of_the_range(session_client, workspace, project, sara):
    _team(workspace, "A", sara)
    for day in (1, 4, 25, 31):
        _item(project, sara, done=date(2026, 3, day))

    weeks = _report(session_client, workspace)["overall"]["weeks"]

    # 31 days: the newest week is whole, the oldest is what is left
    assert [(week["start"], week["end"], week["delivered"]) for week in weeks] == [
        ("2026-03-01", "2026-03-03", 1),
        ("2026-03-04", "2026-03-10", 1),
        ("2026-03-11", "2026-03-17", 0),
        ("2026-03-18", "2026-03-24", 0),
        ("2026-03-25", "2026-03-31", 2),
    ]


@pytest.mark.django_db
def test_weeks_stop_at_today(session_client, workspace, sara):
    _team(workspace, "A", sara)
    today = timezone.now().date()

    running = _report(session_client, workspace, today - timedelta(days=9), today + timedelta(days=30))
    ahead = _report(session_client, workspace, today + timedelta(days=1), today + timedelta(days=30))

    assert [week["end"] for week in running["overall"]["weeks"]] == [
        (today - timedelta(days=7)).isoformat(),
        today.isoformat(),
    ]
    assert ahead["overall"]["weeks"] == []
