# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta

import pytest
from django.utils import timezone

from plane.db.models import (
    Estimate,
    EstimatePoint,
    Issue,
    IssueEstimateValue,
    MemberHourlyRate,
    Module,
    ModuleIssue,
    Project,
    Team,
    TeamMember,
    WorkspaceMember,
)
from plane.utils.company_dashboard import build_company_dashboard, company_dashboard_scope
from plane.utils.demo_seed import DEMO_DAYS, seed_demo_data, seed_demo_extras
from plane.utils.team_dashboard import build_team_dashboard


@pytest.fixture
def seeded(db, workspace, create_user):
    now = timezone.now()
    summary = seed_demo_data(workspace, create_user, now)
    return summary, now


def _dashboard(user, days, now):
    return build_company_dashboard(user, company_dashboard_scope(user)[0], days, now)


@pytest.mark.django_db
def test_it_reports_what_it_made(seeded, workspace):
    summary, _ = seeded

    assert summary["projects"] == Project.objects.filter(workspace=workspace).count() == 3
    assert summary["modules"] == Module.objects.filter(workspace=workspace).count()
    assert summary["work_items"] == Issue.objects.filter(workspace=workspace).count() >= 300
    assert summary["sub_items"] == Issue.objects.filter(workspace=workspace, parent__isnull=False).count() >= 50
    assert summary["people"] == 5


@pytest.mark.django_db
def test_modules_form_a_tree_with_work_and_sub_work(seeded, workspace):
    modules = Module.objects.filter(workspace=workspace)
    assert {module.level for module in modules} == {"epic", "story", "feature"}
    assert modules.filter(parent__level="epic", level="story").exists()
    assert modules.filter(parent__level="story", level="feature").exists()
    assert {"completed", "in-progress", "planned", "paused", "backlog"} <= {module.status for module in modules}
    assert modules.filter(archived_at__isnull=False).exists()
    in_modules = ModuleIssue.objects.filter(workspace=workspace).values_list("issue_id", flat=True)
    # a sub-work item without a module of its own inherits its parent's
    assert Issue.objects.filter(workspace=workspace, parent_id__in=in_modules).exclude(pk__in=in_modules).exists()


@pytest.mark.django_db
def test_dates_lie_in_the_last_120_days(seeded, workspace):
    _, now = seeded
    rows = list(Issue.objects.filter(workspace=workspace).values_list("created_at", "completed_at", "state__group"))
    oldest = now - timedelta(days=DEMO_DAYS)

    assert all(oldest <= created <= now for created, _, _ in rows)
    assert all((done is not None) == (group == "completed") for _, done, group in rows)
    assert all(created <= done <= now for created, done, _ in rows if done)
    assert min(created for created, _, _ in rows) <= now - timedelta(days=100)


@pytest.mark.django_db
def test_every_dashboard_widget_has_something_to_show(seeded, create_user):
    _, now = seeded
    data = _dashboard(create_user, 90, now)

    assert all(week["created"] > 0 for week in data["trend"])
    assert sum(week["delivered"] for week in data["trend"]) >= 80
    assert {row["verdict"] for row in data["modules"]["items"]} == {"late", "over_pace", "nothing_delivered"}
    assert data["modules"]["undated"] > 0
    assert all(count > 0 for count in data["overdue_age"].values())
    planning = data["planning"]
    assert 0 < planning["without_assignee"] < planning["open"]
    assert 0 < planning["without_due_date"] < planning["open"]
    assert 0 < planning["without_estimate"] < planning["estimable"]
    people = [row for row in data["members"] if row["delivered"]]
    assert len(people) >= 5
    assert any(row["logged_seconds"] for row in people)
    for verdict in ("accurate", "over", "under"):
        assert any(row["accuracy"][verdict] for row in people)
    assert any(0 < row["on_time"] < row["with_due_date"] for row in people)


@pytest.mark.django_db
def test_the_demo_people_are_members_who_cannot_sign_in(seeded, workspace, create_user):
    members = WorkspaceMember.objects.filter(workspace=workspace).exclude(member=create_user).select_related("member")

    assert len(members) == 5
    assert all(not row.member.has_usable_password() for row in members)
    assert all(row.member.email.endswith("@example.test") for row in members)


@pytest.mark.django_db
def test_a_second_run_is_refused(seeded, workspace, create_user):
    before = Issue.objects.filter(workspace=workspace).count()

    with pytest.raises(ValueError):
        seed_demo_data(workspace, create_user, timezone.now())

    assert Issue.objects.filter(workspace=workspace).count() == before


@pytest.mark.django_db
def test_it_makes_teams_of_the_demo_people(seeded, workspace, create_user):
    teams = {
        team.name: set(team.team_members.values_list("member__display_name", flat=True))
        for team in Team.objects.filter(workspace=workspace)
    }

    assert set(teams) == {"Demo Backend", "Demo Frontend", "Demo QA"}
    assert all(len(members) >= 2 for members in teams.values())
    # one person works in two teams
    assert teams["Demo Backend"] & teams["Demo QA"]


@pytest.mark.django_db
def test_every_view_of_the_team_dashboard_has_figures(seeded, workspace, create_user):
    _, now = seeded
    today = now.date()

    data = build_team_dashboard(create_user, workspace, today - timedelta(days=89), today, now)

    assert data["views"] == {"points": "ok", "time": "ok", "cost": "ok", "categories": "ok"}
    backend = next(team for team in data["teams"] if team["name"] == "Demo Backend")["figures"]
    assert backend["points"]["measured"] > 0
    assert backend["time"]["measured"] > 0
    assert [line["currency"] for line in backend["cost"]] == ["IRR"]
    assert backend["cost"][0]["measured"] > 0
    assert set(backend["categories"]) == {"Bug", "Chore", "Feature"}


@pytest.mark.django_db
def test_adding_the_extras_again_adds_nothing(seeded, workspace, create_user):
    _, now = seeded

    def counts():
        return [model.objects.count() for model in (Estimate, IssueEstimateValue, MemberHourlyRate, Team, TeamMember)]

    before = counts()
    seed_demo_extras(workspace, create_user, now)

    assert counts() == before


@pytest.mark.django_db
def test_the_extras_leave_the_primary_estimate_alone(seeded, workspace):
    primary = {
        project.identifier: project.estimate.type if project.estimate else None
        for project in Project.objects.filter(workspace=workspace)
    }

    assert primary == {"DPLT": "time", "DMOB": "points", "DSUP": None}


@pytest.mark.django_db
def test_seeded_rial_amounts_stay_in_range(seeded, workspace):
    """Rial rates and costs are both in rials."""
    rates = [rate.amount for rate in MemberHourlyRate.objects.filter(workspace=workspace, currency="IRR")]
    costs = EstimatePoint.objects.filter(workspace=workspace, estimate__type="cost").values_list("value", flat=True)

    assert rates and all(1 <= amount <= 5 for amount in rates)
    assert costs and all(1 <= float(value) <= 100 for value in costs)
