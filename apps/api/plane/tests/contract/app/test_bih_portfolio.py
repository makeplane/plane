# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contracts for BIH portfolios: CRUD, per-viewer visibility, project planning and health updates."""

from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    Module,
    ModuleIssue,
    Portfolio,
    PortfolioProject,
    Project,
    ProjectMember,
    ProjectPlanning,
    ProjectUpdate,
    State,
    User,
    WorkspaceMember,
)


def _user(workspace, email, role):
    user = User.objects.create(email=email, username=email.split("@")[0])
    if role is not None:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _project(workspace, identifier, members):
    """members: {user: role}"""
    project = Project.objects.create(name=identifier, identifier=identifier, workspace=workspace)
    for user, role in members.items():
        ProjectMember.objects.create(project=project, workspace=workspace, member=user, role=role, is_active=True)
    states = {
        group: State.objects.create(name=group, project=project, workspace=workspace, group=group)
        for group in ("backlog", "started", "completed", "cancelled")
    }
    return project, states


def _issue(project, state, **kwargs):
    return Issue.objects.create(name="x", project=project, workspace=project.workspace, state=state, **kwargs)


def _base(workspace):
    return f"/api/workspaces/{workspace.slug}"


@pytest.fixture
def admin(create_user):
    return create_user  # workspace ADMIN (role 20) via the `workspace` fixture


@pytest.fixture
def member(workspace):
    return _user(workspace, "member@plane.so", 15)


@pytest.fixture
def guest(workspace):
    return _user(workspace, "guest@plane.so", 5)


@pytest.mark.contract
@pytest.mark.django_db
class TestPortfolioCrud:
    def test_admin_creates_edits_archives_and_deletes(self, workspace, admin):
        client = _client(admin)
        response = client.post(f"{_base(workspace)}/portfolios/", {"name": "  Khối A  "}, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        pid = response.json()["id"]
        assert response.json()["name"] == "Khối A"
        assert response.json()["state"] == "draft"

        response = client.patch(
            f"{_base(workspace)}/portfolios/{pid}/",
            {"state": "active", "start_date": "2026-01-01", "target_date": "2026-06-30", "lead_id": str(admin.id)},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["state"] == "active"
        assert response.json()["lead"]["id"] == str(admin.id)

        response = client.patch(f"{_base(workspace)}/portfolios/{pid}/", {"archived": True}, format="json")
        assert response.json()["archived_at"] is not None

        assert client.delete(f"{_base(workspace)}/portfolios/{pid}/").status_code == status.HTTP_204_NO_CONTENT
        assert not Portfolio.all_objects.filter(id=pid).exists()

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": ""},
            {"name": "A", "state": "bogus"},
            {"name": "A", "start_date": "2026-02-01", "target_date": "2026-01-01"},
            {"name": "A", "start_date": "not-a-date"},
        ],
    )
    def test_rejects_invalid_payloads(self, workspace, admin, payload):
        response = _client(admin).post(f"{_base(workspace)}/portfolios/", payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not Portfolio.objects.exists()

    def test_lead_must_be_workspace_member(self, workspace, admin):
        outsider = User.objects.create(email="out@plane.so", username="out")
        response = _client(admin).post(
            f"{_base(workspace)}/portfolios/", {"name": "A", "lead_id": str(outsider.id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_member_reads_but_cannot_manage(self, workspace, admin, member):
        portfolio = Portfolio.objects.create(workspace=workspace, name="P")
        client = _client(member)
        assert client.get(f"{_base(workspace)}/portfolios/").status_code == status.HTTP_200_OK
        assert client.post(f"{_base(workspace)}/portfolios/", {"name": "X"}, format="json").status_code == 403
        assert client.patch(f"{_base(workspace)}/portfolios/{portfolio.id}/", {"name": "X"}, format="json").status_code == 403
        assert client.delete(f"{_base(workspace)}/portfolios/{portfolio.id}/").status_code == 403
        portfolio.refresh_from_db()
        assert portfolio.name == "P"

    def test_guest_and_outsider_have_no_access(self, workspace, admin, guest):
        Portfolio.objects.create(workspace=workspace, name="P")
        outsider = User.objects.create(email="out@plane.so", username="out")
        assert _client(guest).get(f"{_base(workspace)}/portfolios/").status_code == 403
        assert _client(outsider).get(f"{_base(workspace)}/portfolios/").status_code == 403

    def test_other_workspace_portfolio_is_404(self, workspace, admin):
        from plane.db.models import Workspace

        other = Workspace.objects.create(name="Other", owner=admin, slug="other")
        foreign = Portfolio.objects.create(workspace=other, name="Foreign")
        response = _client(admin).get(f"{_base(workspace)}/portfolios/{foreign.id}/")
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.contract
@pytest.mark.django_db
class TestPortfolioProjects:
    def test_add_remove_projects_never_touches_projects(self, workspace, admin):
        a, _ = _project(workspace, "AAA", {admin: 20})
        b, _ = _project(workspace, "BBB", {admin: 15})
        portfolio = Portfolio.objects.create(workspace=workspace, name="P")
        client = _client(admin)
        url = f"{_base(workspace)}/portfolios/{portfolio.id}/projects/"

        response = client.post(url, {"project_ids": [str(a.id), str(b.id), str(a.id)]}, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert sorted(response.json()["project_ids"]) == sorted([str(a.id), str(b.id)])
        # adding again is idempotent
        client.post(url, {"project_ids": [str(a.id)]}, format="json")
        assert PortfolioProject.objects.filter(portfolio=portfolio).count() == 2

        assert client.delete(f"{url}{a.id}/").status_code == status.HTTP_204_NO_CONTENT
        assert Project.objects.filter(id=a.id, deleted_at__isnull=True).exists()
        assert list(PortfolioProject.objects.filter(portfolio=portfolio).values_list("project_id", flat=True)) == [b.id]

        client.delete(f"{_base(workspace)}/portfolios/{portfolio.id}/")
        assert Project.objects.filter(id__in=[a.id, b.id]).count() == 2
        assert Project.objects.count() == 2

    def test_project_in_many_portfolios(self, workspace, admin):
        a, _ = _project(workspace, "AAA", {admin: 20})
        p1 = Portfolio.objects.create(workspace=workspace, name="P1")
        p2 = Portfolio.objects.create(workspace=workspace, name="P2")
        client = _client(admin)
        for p in (p1, p2):
            r = client.post(f"{_base(workspace)}/portfolios/{p.id}/projects/", {"project_ids": [str(a.id)]}, format="json")
            assert r.status_code == 201
        assert PortfolioProject.objects.filter(project=a).count() == 2

    def test_cannot_add_project_admin_is_not_member_of(self, workspace, admin, member):
        hidden, _ = _project(workspace, "HID", {member: 20})
        portfolio = Portfolio.objects.create(workspace=workspace, name="P")
        response = _client(admin).post(
            f"{_base(workspace)}/portfolios/{portfolio.id}/projects/", {"project_ids": [str(hidden.id)]}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not PortfolioProject.objects.exists()

    def test_unknown_or_malformed_ids_rejected(self, workspace, admin):
        portfolio = Portfolio.objects.create(workspace=workspace, name="P")
        url = f"{_base(workspace)}/portfolios/{portfolio.id}/projects/"
        client = _client(admin)
        assert client.post(url, {"project_ids": ["nope"]}, format="json").status_code == 403
        assert client.post(url, {"project_ids": []}, format="json").status_code == 400
        assert client.post(url, {"project_ids": "x"}, format="json").status_code == 400

    def test_viewer_only_sees_readable_projects(self, workspace, admin, member):
        shared, states = _project(workspace, "SHR", {admin: 20, member: 15})
        secret, secret_states = _project(workspace, "SEC", {admin: 20})
        guest_limited, _ = _project(workspace, "GST", {admin: 20, member: 5})
        _issue(secret, secret_states["completed"])
        portfolio = Portfolio.objects.create(workspace=workspace, name="P")
        for project in (shared, secret, guest_limited):
            PortfolioProject.objects.create(portfolio=portfolio, project=project, workspace=workspace)

        body = _client(member).get(f"{_base(workspace)}/portfolios/{portfolio.id}/").json()
        assert [p["id"] for p in body["projects"]] == [str(shared.id)]
        assert body["summary"]["hidden_project_count"] == 2
        assert "SEC" not in str(body)
        listing = _client(member).get(f"{_base(workspace)}/portfolios/").json()
        assert listing[0]["project_ids"] == [str(shared.id)]

        # the project detail endpoint enforces the same rule
        assert _client(member).get(f"{_base(workspace)}/portfolio-projects/{secret.id}/").status_code == 404
        assert _client(member).get(f"{_base(workspace)}/portfolio-projects/{shared.id}/").status_code == 200

    def test_deleted_project_drops_out(self, workspace, admin):
        a, _ = _project(workspace, "AAA", {admin: 20})
        portfolio = Portfolio.objects.create(workspace=workspace, name="P")
        PortfolioProject.objects.create(portfolio=portfolio, project=a, workspace=workspace)
        Project.objects.filter(id=a.id).update(deleted_at=timezone.now())
        body = _client(admin).get(f"{_base(workspace)}/portfolios/{portfolio.id}/").json()
        assert body["projects"] == []
        assert body["summary"]["hidden_project_count"] == 0


@pytest.mark.contract
@pytest.mark.django_db
class TestPortfolioMetrics:
    def test_progress_health_overdue_and_milestones_come_from_live_data(self, workspace, admin):
        today = timezone.localdate()
        a, s = _project(workspace, "AAA", {admin: 20})
        b, _ = _project(workspace, "BBB", {admin: 20})
        done = _issue(a, s["completed"])
        _issue(a, s["completed"])
        _issue(a, s["started"], target_date=today - timedelta(days=1))  # overdue work item
        _issue(a, s["cancelled"])
        _issue(a, s["backlog"], is_draft=True)  # drafts don't count
        _issue(a, s["backlog"], archived_at=today)  # archived don't count
        module = Module.objects.create(name="M1", project=a, workspace=workspace, target_date=today)
        ModuleIssue.objects.create(module=module, issue=done, project=a, workspace=workspace)
        ProjectPlanning.objects.create(
            project=a, workspace=workspace, state="execution", target_date=today - timedelta(days=3)
        )
        ProjectPlanning.objects.create(project=b, workspace=workspace, state="completed")
        ProjectUpdate.objects.create(project=a, workspace=workspace, health="on_track")
        ProjectUpdate.objects.create(project=a, workspace=workspace, health="at_risk")

        portfolio = Portfolio.objects.create(workspace=workspace, name="P")
        for project in (a, b):
            PortfolioProject.objects.create(portfolio=portfolio, project=project, workspace=workspace)

        body = _client(admin).get(f"{_base(workspace)}/portfolios/{portfolio.id}/").json()
        rows = {p["identifier"]: p for p in body["projects"]}
        assert rows["AAA"]["progress"]["total"] == 4
        assert rows["AAA"]["progress"]["completed"] == 2
        assert rows["AAA"]["progress"]["percent"] == 67  # 2 of (4 - 1 cancelled)
        assert rows["AAA"]["progress"]["overdue"] == 1
        assert rows["AAA"]["health"] == "at_risk"  # latest update wins
        assert rows["AAA"]["is_overdue"] is True
        assert rows["AAA"]["milestones"][0]["name"] == "M1"
        assert rows["AAA"]["milestones"][0]["completed_issues"] == 1
        assert rows["BBB"]["is_overdue"] is False
        summary = body["summary"]
        assert summary["total_projects"] == 2
        assert summary["completed_projects"] == 1
        assert summary["in_progress_projects"] == 1
        assert summary["at_risk_projects"] == 1
        assert summary["overdue_projects"] == 1
        assert summary["percent"] == 67

        # a change inside the project is reflected immediately (no copy)
        _issue(a, s["completed"])
        body = _client(admin).get(f"{_base(workspace)}/portfolios/{portfolio.id}/").json()
        assert {p["identifier"]: p for p in body["projects"]}["AAA"]["progress"]["completed"] == 3

    def test_empty_portfolio_and_project_without_metadata(self, workspace, admin):
        portfolio = Portfolio.objects.create(workspace=workspace, name="P")
        body = _client(admin).get(f"{_base(workspace)}/portfolios/{portfolio.id}/").json()
        assert body["projects"] == [] and body["summary"]["percent"] == 0
        a, _ = _project(workspace, "AAA", {admin: 20})
        PortfolioProject.objects.create(portfolio=portfolio, project=a, workspace=workspace)
        row = _client(admin).get(f"{_base(workspace)}/portfolios/{portfolio.id}/").json()["projects"][0]
        assert row["planning"] == {"state": "draft", "priority": "none", "start_date": None, "target_date": None}
        assert row["health"] is None and row["latest_update"] is None and row["milestones"] == []


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectPlanningAndUpdates:
    def test_project_admin_sets_planning(self, workspace, admin, member):
        a, _ = _project(workspace, "AAA", {member: 20})
        url = f"{_base(workspace)}/projects/{a.id}/planning/"
        response = _client(member).patch(
            url, {"state": "execution", "priority": "high", "start_date": "2026-01-01", "target_date": "2026-03-01"}, format="json"
        )
        assert response.status_code == 200
        assert response.json()["planning"] == {
            "state": "execution",
            "priority": "high",
            "start_date": "2026-01-01",
            "target_date": "2026-03-01",
        }
        assert _client(member).patch(url, {"target_date": "2025-01-01"}, format="json").status_code == 400
        assert _client(member).patch(url, {"state": "nope"}, format="json").status_code == 400
        assert ProjectPlanning.objects.get(project=a).target_date == date(2026, 3, 1)

    def test_project_member_and_non_member_cannot_set_planning(self, workspace, admin, member):
        a, _ = _project(workspace, "AAA", {member: 15})
        url = f"{_base(workspace)}/projects/{a.id}/planning/"
        assert _client(member).patch(url, {"state": "execution"}, format="json").status_code == 403
        # workspace admin who is not in the project
        assert _client(admin).patch(url, {"state": "execution"}, format="json").status_code == 403
        assert not ProjectPlanning.objects.exists()

    def test_health_updates_permissions(self, workspace, admin, member):
        a, s = _project(workspace, "AAA", {admin: 20, member: 15})
        _issue(a, s["completed"])
        _issue(a, s["started"])
        outsider = _user(workspace, "o@plane.so", 15)
        url = f"{_base(workspace)}/projects/{a.id}/health-updates/"

        response = _client(member).post(url, {"health": "at_risk", "description": "chậm"}, format="json")
        assert response.status_code == 201
        assert (response.json()["completed_issues"], response.json()["total_issues"]) == (1, 2)
        update_id = response.json()["id"]

        assert _client(member).post(url, {"health": "meh"}, format="json").status_code == 400
        assert _client(outsider).post(url, {"health": "on_track"}, format="json").status_code == 403
        assert _client(outsider).get(url).status_code == 403
        # only the author edits; author or project admin deletes
        assert _client(admin).patch(f"{url}{update_id}/", {"health": "on_track"}, format="json").status_code == 403
        assert _client(member).patch(f"{url}{update_id}/", {"health": "off_track"}, format="json").status_code == 200
        assert _client(admin).delete(f"{url}{update_id}/").status_code == 204
        assert not ProjectUpdate.objects.exists()
