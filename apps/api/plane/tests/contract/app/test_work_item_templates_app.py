# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Work item templates: who sees and changes them, dates in working days, and applying them to a product."""

from datetime import date
from unittest import mock

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    IssueAssignee,
    IssueRelation,
    Project,
    ProjectMember,
    State,
    TemplateApplication,
    TemplateApplicationItem,
    User,
    WorkItemTemplate,
    WorkItemTemplateStep,
    WorkspaceMember,
)
from plane.utils.work_item_templates import add_workdays, step_dates
from plane.utils.work_item_types import get_product_work_item_type

ADMIN, MEMBER, GUEST = 20, 15, 5
# 2027-01-15 is a Friday.
FRIDAY = "2027-01-15"


@pytest.fixture(autouse=True)
def _no_celery(mock_celery):
    yield


def make_user(workspace, name, role=MEMBER):
    user = User.objects.create(email=f"{name}@plane.so", username=name, first_name=name, display_name=name)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def make_project(s, name, identifier, members):
    project = Project.objects.create(name=name, identifier=identifier, workspace=s.ws)
    for user, role in members:
        ProjectMember.objects.create(project=project, workspace=s.ws, member=user, role=role)
    for group in ("backlog", "completed"):
        State.objects.create(
            project=project, workspace=s.ws, name=group, group=group, color="#fff", default=group == "backlog"
        )
    return project


@pytest.fixture
def s(db, workspace, create_user):
    class S:
        pass

    s = S()
    workspace.is_team_structure_enabled = True
    workspace.save()
    s.ws, s.root = workspace, create_user
    s.member, s.author, s.partner, s.outsider = (
        make_user(workspace, name) for name in ("member", "author", "partner", "outsider")
    )
    s.guest = make_user(workspace, "guest", GUEST)
    # The product's project; the member also writes in the partners' project, as decided for handovers.
    s.project = make_project(s, "Product", "PRD", [(s.root, ADMIN), (s.member, MEMBER), (s.author, MEMBER)])
    s.partners = make_project(s, "Partners", "PRT", [(s.root, ADMIN), (s.member, MEMBER), (s.partner, MEMBER)])
    s.product = Issue.objects.create(
        project=s.project,
        workspace=s.ws,
        name="Market report",
        type=get_product_work_item_type(s.ws.id),
        start_date=date(2027, 1, 1),
        target_date=date(2027, 1, 20),
    )
    s.templates = f"/api/workspaces/{s.ws.slug}/work-item-templates/"
    s.apply = f"/api/workspaces/{s.ws.slug}/projects/{s.project.id}/issues/{s.product.id}/apply-template/"
    s.tasks = f"/api/workspaces/{s.ws.slug}/projects/{s.project.id}/issues/{s.product.id}/template-tasks/"
    return s


def call(user, method, url, data=None):
    client = APIClient()
    client.force_authenticate(user=user)
    return getattr(client, method)(url, data, format="json")


def body(s, **fields):
    return {
        "name": "Product release",
        "default_project_id": str(s.partners.id),
        "steps": [
            {"name": "Press release", "assignee_id": str(s.partner.id), "start_offset_days": 0, "duration_days": 3},
            {"name": "Partners", "assignee_id": str(s.member.id), "start_offset_days": 3, "duration_days": 5},
            {"name": "Mailing", "start_offset_days": 8, "duration_days": 1, "priority": "high"},
        ],
        **fields,
    }


def create_template(s, user=None, **fields):
    response = call(user or s.author, "post", s.templates, body(s, **fields))
    assert response.status_code == 201, response.data
    return WorkItemTemplate.objects.get(pk=response.data["id"])


class TestWorkdays:
    def test_weekends_are_skipped(self):
        friday = date(2027, 1, 15)
        assert add_workdays(friday, 0) == friday
        assert add_workdays(friday, 1) == date(2027, 1, 18)
        assert add_workdays(friday, 5) == date(2027, 1, 22)
        assert add_workdays(friday, 6) == date(2027, 1, 25)

    def test_weekend_day_zero_moves_to_monday(self):
        assert add_workdays(date(2027, 1, 16), 0) == date(2027, 1, 18)
        assert add_workdays(date(2027, 1, 17), 1) == date(2027, 1, 19)

    def test_across_the_year(self):
        assert add_workdays(date(2026, 12, 31), 2) == date(2027, 1, 4)

    def test_the_last_day_of_the_duration_counts(self):
        assert step_dates(date(2027, 1, 15), 0, 1) == (date(2027, 1, 15), date(2027, 1, 15))
        assert step_dates(date(2027, 1, 15), 0, 3) == (date(2027, 1, 15), date(2027, 1, 19))
        assert step_dates(date(2027, 1, 15), 3, 5) == (date(2027, 1, 20), date(2027, 1, 26))


@pytest.mark.django_db
class TestTemplates:
    def test_member_creates_and_everyone_but_guests_reads(self, s):
        template = create_template(s)
        assert [step.name for step in template.steps.order_by("sort_order")] == ["Press release", "Partners", "Mailing"]
        listed = call(s.outsider, "get", s.templates)
        assert listed.status_code == 200
        assert listed.data[0]["total_days"] == 9
        assert listed.data[0]["can_edit"] is False
        assert call(s.author, "get", s.templates).data[0]["can_edit"] is True
        assert call(s.guest, "get", s.templates).status_code == 403
        assert call(s.guest, "post", s.templates, body(s, name="Other")).status_code == 403

    def test_only_author_and_admin_change_it(self, s):
        template = create_template(s)
        url = f"{s.templates}{template.id}/"
        assert call(s.outsider, "patch", url, {"name": "Mine"}).status_code == 403
        assert call(s.outsider, "delete", url).status_code == 403
        assert call(s.author, "patch", url, {"name": "Release"}).status_code == 200
        assert call(s.root, "patch", url, {"is_active": False}).data["is_active"] is False
        assert call(s.root, "delete", url).status_code == 204
        assert not WorkItemTemplate.objects.filter(pk=template.pk).exists()

    def test_steps_are_replaced_as_a_whole(self, s):
        template = create_template(s)
        steps = [{"name": "Only", "start_offset_days": 0, "duration_days": 2}]
        response = call(s.author, "patch", f"{s.templates}{template.id}/", {"steps": steps})
        assert response.status_code == 200, response.data
        assert [step["name"] for step in response.data["steps"]] == ["Only"]
        assert WorkItemTemplateStep.all_objects.filter(template=template).count() == 1

    @pytest.mark.parametrize(
        "fields",
        [
            {"name": " "},
            {"steps": []},
            {"steps": [{"name": "A", "start_offset_days": 0, "duration_days": 0}]},
            {"steps": [{"name": "A", "start_offset_days": -1, "duration_days": 1}]},
            {"steps": [{"name": "", "start_offset_days": 0, "duration_days": 1}]},
            {"steps": [{"name": "A", "start_offset_days": 0, "duration_days": 1, "priority": "huge"}]},
            {"steps": [{"name": "A", "start_offset_days": 0, "duration_days": 1}] * 51},
        ],
    )
    def test_invalid_templates(self, s, fields):
        assert call(s.author, "post", s.templates, body(s, **fields)).status_code == 400

    def test_names_are_unique_and_assignees_from_the_workspace(self, s):
        create_template(s)
        assert call(s.author, "post", s.templates, body(s)).status_code == 400
        stranger = User.objects.create(email="x@plane.so", username="x")
        steps = [{"name": "A", "assignee_id": str(stranger.id), "start_offset_days": 0, "duration_days": 1}]
        assert call(s.author, "post", s.templates, body(s, name="B", steps=steps)).status_code == 400


@pytest.mark.django_db
class TestApply:
    def test_preview_creates_nothing(self, s):
        template = create_template(s)
        response = call(
            s.member, "post", s.apply, {"template_id": str(template.id), "start_date": FRIDAY, "preview": True}
        )
        assert response.status_code == 200, response.data
        assert response.data["project_id"] == str(s.partners.id)
        dates = [(str(item["start_date"]), str(item["target_date"])) for item in response.data["items"]]
        assert dates == [("2027-01-15", "2027-01-19"), ("2027-01-20", "2027-01-26"), ("2027-01-27", "2027-01-27")]
        assert [w["code"] for w in response.data["items"][1]["warnings"]] == ["AFTER_PRODUCT_END"]
        assert not TemplateApplication.objects.exists()
        assert not Issue.objects.filter(project=s.partners).exists()

    def test_tasks_go_to_another_project_related_to_the_product(self, s):
        template = create_template(s, link_sequence=True)
        response = call(s.member, "post", s.apply, {"template_id": str(template.id), "start_date": FRIDAY})
        assert response.status_code == 201, response.data
        tasks = list(Issue.issue_objects.filter(project=s.partners).order_by("sequence_id"))
        assert [task.name for task in tasks] == ["Press release", "Partners", "Mailing"]
        assert all(task.parent_id is None for task in tasks)
        assert str(tasks[0].start_date) == FRIDAY and str(tasks[2].target_date) == "2027-01-27"
        assert tasks[2].priority == "high"
        assignees = {row.issue_id: row.assignee_id for row in IssueAssignee.objects.filter(issue__in=tasks)}
        assert assignees == {tasks[0].id: s.partner.id, tasks[1].id: s.member.id}
        related = IssueRelation.objects.filter(issue=s.product, relation_type="relates_to")
        assert set(related.values_list("related_issue_id", flat=True)) == {task.id for task in tasks}
        chain = IssueRelation.objects.filter(relation_type="blocked_by")
        assert set(chain.values_list("issue_id", "related_issue_id")) == {
            (tasks[1].id, tasks[0].id),
            (tasks[2].id, tasks[1].id),
        }
        assert TemplateApplicationItem.objects.filter(application__product=s.product).count() == 3

    def test_tasks_in_the_product_project_are_its_children(self, s):
        template = create_template(s)
        response = call(
            s.member,
            "post",
            s.apply,
            {"template_id": str(template.id), "target_project_id": str(s.project.id), "start_date": FRIDAY},
        )
        assert response.status_code == 201, response.data
        tasks = Issue.issue_objects.filter(project=s.project).exclude(pk=s.product.pk)
        assert tasks.count() == 3 and all(task.parent_id == s.product.id for task in tasks)
        assert not IssueRelation.objects.exists()
        # The partner is not in the product's project, so the step is left without an assignee.
        assert not IssueAssignee.objects.filter(assignee=s.partner).exists()

    def test_assignee_outside_the_project_is_a_warning(self, s):
        template = create_template(s)
        response = call(
            s.member,
            "post",
            s.apply,
            {"template_id": str(template.id), "target_project_id": str(s.project.id), "preview": True},
        )
        first = response.data["items"][0]
        assert first["assignee_id"] is None
        assert first["warnings"][0]["code"] == "ASSIGNEE_NOT_PROJECT_MEMBER"

    def test_overrides_of_the_preview(self, s):
        template = create_template(s)
        steps = [
            {"index": 0, "assignee_id": None, "target_date": "2027-01-29"},
            {"index": 2, "start_date": "2027-01-26"},
        ]
        response = call(
            s.member, "post", s.apply, {"template_id": str(template.id), "start_date": FRIDAY, "steps": steps}
        )
        assert response.status_code == 201, response.data
        first, _, last = response.data["issues"]
        assert str(first["target_date"]) == "2027-01-29" and str(last["start_date"]) == "2027-01-26"
        assert not IssueAssignee.objects.filter(issue_id=first["id"]).exists()

    @pytest.mark.parametrize(
        "steps",
        [
            [{"index": 7}],
            [{"index": 0, "start_date": "2027-02-01", "target_date": "2027-01-20"}],
            [{"index": 0, "assignee_id": "OUTSIDER"}],
            [{"index": 0, "start_date": "soon"}],
            [{"index": 0, "assignee_id": "nobody"}],
            [{"index": [0]}],
            [{"index": True}],
            [{"name": "no index"}],
        ],
    )
    def test_bad_overrides(self, s, steps):
        template = create_template(s)
        for step in steps:
            if step.get("assignee_id") == "OUTSIDER":
                step["assignee_id"] = str(s.outsider.id)
        response = call(s.member, "post", s.apply, {"template_id": str(template.id), "steps": steps})
        assert response.status_code == 400
        assert not Issue.objects.filter(project=s.partners).exists()

    @pytest.mark.parametrize("fields", [{"steps": 5}, {"start_date": "9999-12-31"}, {"start_date": "soon"}])
    def test_malformed_requests(self, s, fields):
        template = create_template(s)
        response = call(s.member, "post", s.apply, {"template_id": str(template.id), "preview": True, **fields})
        assert response.status_code == 400

    def test_history_webhooks_and_versions_as_in_ordinary_creation(self, s, mock_celery):
        template = create_template(s, link_sequence=True)
        mock_celery.reset_mock()
        response = call(s.member, "post", s.apply, {"template_id": str(template.id), "start_date": FRIDAY})
        assert response.status_code == 201, response.data
        ids = [issue["id"] for issue in response.data["issues"]]
        sent = [c.kwargs for c in mock_celery.call_args_list]
        assert [k["issue_id"] for k in sent if k.get("type") == "issue.activity.created"] == ids
        assert [k["model_id"] for k in sent if k.get("model_name") == "issue"] == ids
        assert [k["issue_id"] for k in sent if k.get("is_creating")] == ids
        related = [k["issue_id"] for k in sent if k.get("type") == "issue_relation.activity.created"]
        assert related == [str(s.product.id), ids[1], ids[2]]

    def test_no_write_access_in_the_target_project(self, s):
        template = create_template(s)
        # The author writes in the product's project but is not in the partners' one.
        response = call(s.author, "post", s.apply, {"template_id": str(template.id)})
        assert response.status_code == 403
        ProjectMember.objects.create(project=s.partners, workspace=s.ws, member=s.author, role=GUEST)
        assert call(s.author, "post", s.apply, {"template_id": str(template.id)}).status_code == 403
        assert not Issue.objects.filter(project=s.partners).exists()

    def test_reader_of_the_product_must_write_in_its_project(self, s):
        template = create_template(s)
        assert call(s.partner, "post", s.apply, {"template_id": str(template.id)}).status_code == 403
        assert call(s.outsider, "post", s.apply, {"template_id": str(template.id)}).status_code == 403

    def test_only_products_and_active_templates(self, s):
        template = create_template(s)
        task = Issue.objects.create(project=s.project, workspace=s.ws, name="Plain task")
        url = s.apply.replace(str(s.product.id), str(task.id))
        assert call(s.member, "post", url, {"template_id": str(template.id)}).status_code == 404
        template.is_active = False
        template.save()
        assert call(s.member, "post", s.apply, {"template_id": str(template.id)}).data["error"] == "TEMPLATE_NOT_FOUND"

    def test_repeated_application_warns(self, s):
        template = create_template(s)
        assert call(s.member, "post", s.apply, {"template_id": str(template.id)}).status_code == 201
        preview = call(s.member, "post", s.apply, {"template_id": str(template.id), "preview": True})
        assert [w["code"] for w in preview.data["warnings"]] == ["ALREADY_APPLIED"]

    def test_failure_creates_nothing(self, s):
        template = create_template(s)
        with mock.patch(
            "plane.utils.work_item_templates.IssueRelation.objects.bulk_create", side_effect=RuntimeError("boom")
        ):
            response = call(s.member, "post", s.apply, {"template_id": str(template.id)})
        assert response.status_code == 500
        assert not Issue.objects.filter(project=s.partners).exists()
        assert not TemplateApplication.objects.exists()

    def test_deleting_the_template_keeps_tasks(self, s):
        template = create_template(s)
        call(s.member, "post", s.apply, {"template_id": str(template.id)})
        assert call(s.author, "delete", f"{s.templates}{template.id}/").status_code == 204
        assert Issue.issue_objects.filter(project=s.partners).count() == 3
        assert TemplateApplication.objects.get().template_name == "Product release"


@pytest.mark.django_db
class TestTemplateTasks:
    def test_lists_tasks_of_projects_the_reader_is_in(self, s):
        template = create_template(s)
        call(s.member, "post", s.apply, {"template_id": str(template.id), "start_date": FRIDAY})
        listed = call(s.member, "get", s.tasks)
        assert listed.status_code == 200
        assert [row["name"] for row in listed.data] == ["Press release", "Partners", "Mailing"]
        assert listed.data[0]["project_identifier"] == "PRT" and listed.data[0]["same_project"] is False
        assert listed.data[0]["assignee_ids"] == [str(s.partner.id)]
        assert listed.data[0]["template_name"] == "Product release"
        # The author reads the product but is not in the partners' project.
        assert call(s.author, "get", s.tasks).data == []
        assert call(s.outsider, "get", s.tasks).status_code == 403
