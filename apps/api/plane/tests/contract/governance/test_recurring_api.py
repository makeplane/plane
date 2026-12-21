from datetime import date, datetime, timezone as dt_timezone
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import User, WorkspaceMember
from plane.db.models.workspace import Team
from plane.rbac.bootstrap import assign_role
from plane.rbac.models import Role, TeamMembership
from plane.recurring.models import TodoItem, TodoPeriod, TodoTemplate
from plane.recurring.services import generate_due_todos, period_bounds
from plane.rbac.models import RoleAssignment


def make_member(workspace, role=15):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"user-{unique}@plane.so", username=f"user_{unique}", first_name="Worker")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def make_role(workspace, name, keys, base_role=15):
    role = Role.objects.create(workspace=workspace, name=name, base_role=base_role)
    from plane.rbac.models import Permission

    role.permissions.set(Permission.objects.filter(key__in=keys))
    return role


def make_template(workspace, **overrides):
    today = date.today()
    data = {
        "workspace": workspace,
        "name": f"Task {uuid4().hex[:6]}",
        "cadence": "weekly",
        "interval": 1,
        "start_date": today,
    }
    data.update(overrides)
    return TodoTemplate.objects.create(**data)


@pytest.mark.contract
@pytest.mark.django_db
class TestRecurringEngine:
    def test_period_bounds_for_cadences(self):
        start = date(2026, 1, 31)
        assert period_bounds(start, "weekly", 1) == (date(2026, 1, 31), date(2026, 2, 6))
        monthly = period_bounds(start, "monthly", 1)
        assert monthly == (date(2026, 1, 31), date(2026, 2, 27))
        quarterly = period_bounds(date(2026, 1, 1), "quarterly", 1)
        assert quarterly == (date(2026, 1, 1), date(2026, 3, 31))
        daily = period_bounds(date(2026, 3, 1), "daily", 1)
        assert daily == (date(2026, 3, 1), date(2026, 3, 1))

    def test_generation_is_idempotent_and_creates_items(self, workspace):
        user = make_member(workspace)
        template = make_template(workspace, start_date=date(2026, 1, 5))
        template.assignees.add(user)
        from plane.recurring.models import TodoTemplateItem

        TodoTemplateItem.objects.create(template=template, title="Prepare weekly report", sort_order=1)
        TodoTemplateItem.objects.create(template=template, title="Review field notes", sort_order=2)

        now = datetime(2026, 1, 20, 12, 0, tzinfo=dt_timezone.utc)
        first = generate_due_todos(now=now, workspace=workspace)
        assert first["generated_periods"] == 3  # weeks of Jan 5, Jan 12, Jan 19
        assert first["generated_items"] == 6
        assert TodoPeriod.objects.filter(template=template, assignee=user).count() == 3
        assert TodoItem.objects.filter(period__template=template).count() == 6

        second = generate_due_todos(now=now, workspace=workspace)
        assert second["generated_periods"] == 0
        assert second["generated_items"] == 0
        assert TodoPeriod.objects.filter(template=template, assignee=user).count() == 3

    def test_generation_uses_east_africa_local_date(self, workspace):
        user = make_member(workspace)
        template = make_template(workspace, cadence="daily", interval=1, start_date=date(2026, 1, 5))
        template.assignees.add(user)

        # 22:30 UTC on Jan 6 is already 01:30 EAT on Jan 7, so Jan 7 must be generated too.
        now = datetime(2026, 1, 6, 22, 30, tzinfo=dt_timezone.utc)
        result = generate_due_todos(now=now, workspace=workspace)
        assert result["generated_periods"] == 3
        assert set(
            TodoPeriod.objects.filter(template=template, assignee=user).values_list("period_start", flat=True)
        ) == {date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)}

    def test_assignee_by_role_and_team(self, workspace):
        role = make_role(workspace, "Field Researchers", ["tasks.view"], base_role=15)
        role_user = make_member(workspace)
        assign_role(workspace, role_user, role, actor=workspace.owner)

        team = Team.objects.create(workspace=workspace, name=f"Team {uuid4().hex[:5]}")
        team_user = make_member(workspace)
        TeamMembership.objects.create(workspace=workspace, team=team, member=team_user)

        role_template = make_template(workspace, assignee_role=role)
        team_template = make_template(workspace, assignee_team=team)

        generate_due_todos(now=datetime.combine(date.today(), datetime.min.time(), tzinfo=dt_timezone.utc), workspace=workspace)
        assert TodoPeriod.objects.filter(template=role_template, assignee=role_user).exists()
        assert TodoPeriod.objects.filter(template=team_template, assignee=team_user).exists()

    def test_template_without_assignees_generates_nothing(self, workspace):
        template = make_template(workspace)
        from plane.recurring.models import TodoTemplateItem

        TodoTemplateItem.objects.create(template=template, title="Nobody's task")
        result = generate_due_todos(workspace=workspace)
        assert result["generated_periods"] == 0
        assert not TodoPeriod.objects.filter(template=template).exists()

    def test_api_template_generate_complete_and_permissions(self, workspace, create_user):
        slug = workspace.slug
        admin = client_for(create_user)
        worker = make_member(workspace, role=15)
        other = make_member(workspace, role=15)
        assign_role(workspace, other, Role.objects.get(workspace=workspace, name="Research Assistance"), actor=create_user)
        viewer = make_member(workspace, role=5)
        worker_client = client_for(worker)
        other_client = client_for(other)
        viewer_client = client_for(viewer)

        response = admin.post(
            f"/api/workspaces/{slug}/recurring/templates/",
            {
                "name": "Weekly Office Checklist",
                "cadence": "weekly",
                "interval": 1,
                "start_date": date.today().isoformat(),
                "assignee_ids": [str(worker.id)],
                "items": [
                    {"title": "Submit weekly plan", "sort_order": 1},
                    {"title": "File expense report", "sort_order": 2},
                ],
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        template_id = response.data["id"]
        assert len(response.data["items"]) == 2

        # Viewer cannot create templates or generate.
        assert viewer_client.post(
            f"/api/workspaces/{slug}/recurring/templates/",
            {"name": "Nope", "cadence": "weekly", "start_date": date.today().isoformat(), "items": [{"title": "X"}]},
            format="json",
        ).status_code == status.HTTP_403_FORBIDDEN
        assert viewer_client.post(f"/api/workspaces/{slug}/recurring/generate/").status_code == status.HTTP_403_FORBIDDEN

        generate = admin.post(f"/api/workspaces/{slug}/recurring/generate/")
        assert generate.status_code == status.HTTP_200_OK
        assert generate.data["generated_periods"] == 1
        assert generate.data["generated_items"] == 2

        worker_todos = worker_client.get(f"/api/workspaces/{slug}/recurring/todos/")
        assert worker_todos.status_code == status.HTTP_200_OK
        assert len(worker_todos.data) == 1
        period = worker_todos.data[0]
        assert str(period["template"]) == str(template_id)
        assert period["progress"]["total"] == 2
        item_ids = [item["id"] for item in period["items"]]

        # Another regular member cannot see worker's todos (filter forced to own).
        other_todos = other_client.get(f"/api/workspaces/{slug}/recurring/todos/?assignee_id={worker.id}")
        assert other_todos.status_code == status.HTTP_200_OK
        assert other_todos.data == []

        # Worker completes own item.
        complete = worker_client.patch(
            f"/api/workspaces/{slug}/recurring/todos/{period['id']}/items/{item_ids[0]}/",
            {"is_completed": True, "notes": "Done on Friday"},
            format="json",
        )
        assert complete.status_code == status.HTTP_200_OK, complete.data
        assert complete.data["progress"]["completed"] == 1
        assert complete.data["period_status"] == "open"

        # Viewer lacks recurring.complete.
        denied = viewer_client.patch(
            f"/api/workspaces/{slug}/recurring/todos/{period['id']}/items/{item_ids[1]}/",
            {"is_completed": True},
            format="json",
        )
        assert denied.status_code == status.HTTP_403_FORBIDDEN

        # Other regular member lacks permission to mutate worker's todo.
        other_attempt = other_client.patch(
            f"/api/workspaces/{slug}/recurring/todos/{period['id']}/items/{item_ids[1]}/",
            {"is_completed": True},
            format="json",
        )
        assert other_attempt.status_code == status.HTTP_403_FORBIDDEN

        # Complete final item -> period completed.
        complete2 = worker_client.patch(
            f"/api/workspaces/{slug}/recurring/todos/{period['id']}/items/{item_ids[1]}/",
            {"is_completed": True},
            format="json",
        )
        assert complete2.data["period_status"] == "completed"
        assert complete2.data["progress"]["percent"] == 100.0

        # Senior Management role has view_all and reports; sees worker's summary.
        senior_role = Role.objects.get(workspace=workspace, name="Senior Management")
        senior = make_member(workspace, role=5)
        assign_role(workspace, senior, senior_role, actor=create_user)
        summary = client_for(senior).get(f"/api/workspaces/{slug}/recurring/summary/")
        assert summary.status_code == status.HTTP_200_OK
        rows = summary.data["summary"]
        assert any(r["assignee_id"] == str(worker.id) and r["completed_items"] == 2 for r in rows)

        # A custom role with recurring.manage can edit templates; without it viewer cannot.
        manager_role = make_role(
            workspace,
            "Office Coordinator",
            ["recurring.view", "recurring.view_all", "recurring.manage", "recurring.complete"],
            base_role=15,
        )
        coordinator = make_member(workspace, role=15)
        assign_role(workspace, coordinator, manager_role, actor=create_user)
        patch = client_for(coordinator).patch(
            f"/api/workspaces/{slug}/recurring/templates/{template_id}/",
            {"description": "Updated checklist"},
            format="json",
        )
        assert patch.status_code == status.HTTP_200_OK, patch.data

        # Template validation: empty items and bad assignee.
        bad = admin.post(
            f"/api/workspaces/{slug}/recurring/templates/",
            {
                "name": "Invalid",
                "cadence": "weekly",
                "start_date": date.today().isoformat(),
                "assignee_ids": [str(uuid4())],
                "items": [],
            },
            format="json",
        )
        assert bad.status_code == status.HTTP_400_BAD_REQUEST
