# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

"""A project's module progress per attribute, read by the Home project report."""

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag, WorkspaceFeatureFlag
from plane.db.models import (
    Estimate,
    EstimatePoint,
    Issue,
    IssueSpendValue,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Reporting", identifier="RPT", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def points(project):
    estimate = Estimate.objects.create(name="points", type="points", project=project, last_used=True)
    project.estimate = estimate
    project.save()
    return estimate


def _url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/module-report/"


@pytest.mark.django_db
def test_reports_module_progress_for_the_selected_attribute(session_client, project, points):
    done_state = State.objects.create(name="Done", group="completed", project=project, workspace=project.workspace)
    todo_state = State.objects.create(name="Todo", group="unstarted", project=project, workspace=project.workspace)
    module = Module.objects.create(name="Checkout", project=project, workspace=project.workspace, level="epic")
    done = Issue.objects.create(name="done", project=project, state=done_state)
    todo = Issue.objects.create(name="todo", project=project, state=todo_state)
    ModuleIssue.objects.create(module=module, issue=done, project=project, workspace=project.workspace)
    ModuleIssue.objects.create(module=module, issue=todo, project=project, workspace=project.workspace)
    IssueSpendValue.objects.create(issue=done, estimate=points, amount=3, project=project, workspace=project.workspace)
    IssueSpendValue.objects.create(issue=todo, estimate=points, amount=1, project=project, workspace=project.workspace)

    response = session_client.get(_url(project), {"estimate_id": str(points.id)})

    assert response.status_code == status.HTTP_200_OK
    assert response.data["selected_attribute_id"] == str(points.id)
    assert response.data["value_available"] is True
    row = response.data["modules"][0]
    assert row["level"] == "epic"
    assert row["work_items"] == 2
    assert row["done_work_items"] == 1
    assert row["value"] == 4.0
    assert row["done_value"] == 3.0
    assert row["progress"] == 75
    assert response.data["module_status"]["planned"] == 1


@pytest.mark.django_db
def test_counts_point_spend_picked_from_the_scale(session_client, project, points):
    done_state = State.objects.create(name="Done", group="completed", project=project, workspace=project.workspace)
    module = Module.objects.create(name="Checkout", project=project, workspace=project.workspace)
    scope = {"project": project, "workspace": project.workspace}
    five = EstimatePoint.objects.create(estimate=points, key=1, value="5", **scope)
    unnumbered = EstimatePoint.objects.create(estimate=points, key=2, value="XL", **scope)
    for name, point in (("counted", five), ("unnumbered", unnumbered)):
        issue = Issue.objects.create(name=name, project=project, state=done_state)
        ModuleIssue.objects.create(module=module, issue=issue, **scope)
        IssueSpendValue.objects.create(issue=issue, estimate=points, estimate_point=point, **scope)

    response = session_client.get(_url(project), {"estimate_id": str(points.id)})

    row = response.data["modules"][0]
    assert row["value"] == 5.0
    assert row["done_value"] == 5.0


@pytest.fixture
def report_flag(project):
    """The project report flag, active, with the free plan that the workspace resolves to.

    Created after the plan so the default grant signal does not add a grant on its own.
    """
    Plan.objects.create(code="free", name="Free", is_active=True)
    return FeatureFlag.objects.create(
        code="project_report", name="Project report", limit_type="boolean", is_active=True
    )


@pytest.mark.django_db
def test_report_is_refused_when_the_plan_does_not_grant_the_flag(session_client, project, points, report_flag):
    response = session_client.get(_url(project), {"estimate_id": str(points.id)})

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["code"] == "feature_not_in_plan"


@pytest.mark.django_db
def test_report_is_refused_when_the_workspace_switched_the_flag_off(session_client, project, points, report_flag):
    PlanFeatureFlag.objects.create(plan=Plan.objects.get(code="free"), feature_flag=report_flag, is_enabled=True)

    WorkspaceFeatureFlag.objects.create(workspace=project.workspace, feature_flag=report_flag, is_enabled=False)

    response = session_client.get(_url(project), {"estimate_id": str(points.id)})

    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_report_is_served_when_the_plan_grants_the_flag_and_the_workspace_switched_it_on(
    session_client, project, points, report_flag
):
    PlanFeatureFlag.objects.create(plan=Plan.objects.get(code="free"), feature_flag=report_flag, is_enabled=True)
    WorkspaceFeatureFlag.objects.create(workspace=project.workspace, feature_flag=report_flag, is_enabled=True)

    response = session_client.get(_url(project), {"estimate_id": str(points.id)})

    assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_unknown_attribute_is_rejected(session_client, project, points):
    response = session_client.get(_url(project), {"estimate_id": "00000000-0000-0000-0000-000000000000"})

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_reports_the_project_work_items_by_state_group_and_priority(session_client, project):
    done_state = State.objects.create(name="Done", group="completed", project=project, workspace=project.workspace)
    todo_state = State.objects.create(name="Todo", group="unstarted", project=project, workspace=project.workspace)
    Issue.objects.create(name="a", project=project, state=done_state, priority="urgent")
    Issue.objects.create(name="b", project=project, state=todo_state, priority="urgent")
    Issue.objects.create(name="c", project=project, state=todo_state, priority="low")

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["work_item_status"]["completed"] == 1
    assert response.data["work_item_status"]["unstarted"] == 2
    urgent = next(row for row in response.data["work_item_priority"] if row["priority"] == "urgent")
    assert (urgent["work_items"], urgent["done_work_items"], urgent["progress"]) == (2, 1, 50)


@pytest.mark.django_db
def test_a_project_without_estimates_reports_on_its_work_items_count(session_client, project):
    done_state = State.objects.create(name="Done", group="completed", project=project, workspace=project.workspace)
    todo_state = State.objects.create(name="Todo", group="unstarted", project=project, workspace=project.workspace)
    module = Module.objects.create(name="Checkout", project=project, workspace=project.workspace)
    scope = {"project": project, "workspace": project.workspace}
    for name, state in (("a", done_state), ("b", done_state), ("c", todo_state)):
        issue = Issue.objects.create(name=name, project=project, state=state)
        ModuleIssue.objects.create(module=module, issue=issue, **scope)

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["selected_attribute_id"] == "work_items"
    assert response.data["value_available"] is True
    assert [attribute["type"] for attribute in response.data["attributes"]] == ["work_items"]
    row = response.data["modules"][0]
    assert (row["value"], row["done_value"], row["progress"]) == (3.0, 2.0, 67)


@pytest.mark.django_db
def test_the_work_items_count_is_offered_beside_the_estimates_and_can_be_picked(session_client, project, points):
    done_state = State.objects.create(name="Done", group="completed", project=project, workspace=project.workspace)
    module = Module.objects.create(name="Checkout", project=project, workspace=project.workspace)
    scope = {"project": project, "workspace": project.workspace}
    issue = Issue.objects.create(name="a", project=project, state=done_state)
    ModuleIssue.objects.create(module=module, issue=issue, **scope)
    IssueSpendValue.objects.create(issue=issue, estimate=points, amount=8, **scope)

    default = session_client.get(_url(project))
    picked = session_client.get(_url(project), {"estimate_id": str(points.id)})

    # the work items count is the default; the estimate is an option beside it
    assert default.data["selected_attribute_id"] == "work_items"
    assert default.data["modules"][0]["value"] == 1.0
    assert [attribute["type"] for attribute in default.data["attributes"]] == ["points", "work_items"]
    assert picked.status_code == status.HTTP_200_OK
    assert picked.data["selected_attribute_id"] == str(points.id)
    assert picked.data["modules"][0]["value"] == 8.0


@pytest.mark.django_db
def test_without_the_work_items_flag_the_primary_estimate_stays_the_default(
    session_client, project, points, work_items_flag
):
    response = session_client.get(_url(project))

    assert response.data["selected_attribute_id"] == str(points.id)
    assert [attribute["type"] for attribute in response.data["attributes"]] == ["points"]


@pytest.fixture
def work_items_flag(db, workspace, project):
    """The work items count flag, active. The plan is created before it so the default grant signal adds nothing."""
    Plan.objects.create(code="free", name="Free", is_active=True)
    return FeatureFlag.objects.create(
        code="project_report_work_items", name="Work items report", limit_type="boolean", is_active=True
    )


@pytest.mark.django_db
def test_the_work_items_option_is_hidden_and_refused_when_the_plan_does_not_grant_its_flag(
    session_client, project, work_items_flag
):
    response = session_client.get(_url(project))
    refused = session_client.get(_url(project), {"estimate_id": "work_items"})

    assert response.status_code == status.HTTP_200_OK
    assert response.data["attributes"] == []
    assert response.data["selected_attribute_id"] is None
    assert response.data["value_available"] is False
    assert refused.status_code == status.HTTP_403_FORBIDDEN
    assert refused.data["code"] == "feature_not_in_plan"


@pytest.mark.django_db
def test_the_work_items_option_is_served_when_the_plan_grants_its_flag_and_the_workspace_switched_it_on(
    session_client, project, work_items_flag
):
    PlanFeatureFlag.objects.create(plan=Plan.objects.get(code="free"), feature_flag=work_items_flag, is_enabled=True)
    WorkspaceFeatureFlag.objects.create(workspace=project.workspace, feature_flag=work_items_flag, is_enabled=True)

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["selected_attribute_id"] == "work_items"
    assert [attribute["type"] for attribute in response.data["attributes"]] == ["work_items"]
