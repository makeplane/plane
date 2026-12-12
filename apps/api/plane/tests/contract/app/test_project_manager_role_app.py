# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The project Manager role: a Member who may also delete, cancel and estimate work."""

import pytest
from django.utils import timezone
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.db.models import (
    Cycle,
    Estimate,
    EstimatePoint,
    Intake,
    IntakeIssue,
    Issue,
    IssueWorklog,
    Module,
    Project,
    ProjectMember,
    State,
    StateGroup,
    User,
    WorkspaceMember,
)
from plane.utils.error_codes import ERROR_CODES

ADMIN, MANAGER, MEMBER, GUEST = 20, 18, 15, 5


def _state(project, name, group, default=False):
    return State.objects.create(
        name=name, group=group, color="#000000", project=project, workspace=project.workspace, default=default
    )


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Roles", identifier="RL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=ADMIN)
    _state(project, "Backlog", StateGroup.BACKLOG, default=True)
    return project


@pytest.fixture
def states(project):
    return {
        "backlog": State.objects.get(project=project, name="Backlog"),
        "started": _state(project, "Doing", StateGroup.STARTED),
        "cancelled": _state(project, "Dropped", StateGroup.CANCELLED),
    }


@pytest.fixture
def people(workspace, project):
    """One project member of each role below admin."""
    created = {}
    for name, role in [("manager", MANAGER), ("member", MEMBER), ("guest", GUEST)]:
        user = User.objects.create(email=f"{name}@plane.so", username=name, display_name=name)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=GUEST if role == GUEST else MEMBER)
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
        created[name] = user
    return created


@pytest.fixture
def acting(api_client, people, create_user):
    """A client signed in as the person named."""

    def _acting(name):
        api_client.force_authenticate(user=create_user if name == "admin" else people[name])
        return api_client

    return _acting


def _base(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}"


def _item(project, author, name="work"):
    issue = Issue(name=name, project=project, workspace=project.workspace)
    issue.save(created_by_id=author.id)
    return issue


def _module(project, author, name="release"):
    module = Module(name=name, project=project, workspace=project.workspace)
    module.save(created_by_id=author.id)
    return module


def _cycle(project, author):
    cycle = Cycle(name="sprint", project=project, workspace=project.workspace, owned_by=author)
    cycle.save(created_by_id=author.id)
    return cycle


def _point(project):
    estimate = Estimate.objects.create(name="points", type="points", project=project, last_used=True)
    project.estimate = estimate
    project.save()
    return EstimatePoint.objects.create(estimate=estimate, project=project, key=1, value="3")


def _refused(response):
    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
    assert response.data["error_code"] == ERROR_CODES["PROJECT_MANAGER_REQUIRED"]


def _restrict_plan():
    """An active flag no plan grants: the workspace does not have the role."""
    FeatureFlag.objects.update_or_create(code="project_manager_role", defaults={"name": "manager", "is_active": True})


# delete


@pytest.mark.contract
@pytest.mark.django_db
def test_only_a_manager_or_admin_deletes_a_work_item(acting, project, people):
    for name in ("member", "guest"):
        own = _item(project, people[name])
        _refused(acting(name).delete(f"{_base(project)}/issues/{own.id}/"))
        assert Issue.objects.filter(pk=own.pk).exists()

    theirs = _item(project, people["member"])
    response = acting("manager").delete(f"{_base(project)}/issues/{theirs.id}/")
    assert response.status_code == status.HTTP_204_NO_CONTENT


@pytest.mark.contract
@pytest.mark.django_db
def test_a_manager_deletes_in_bulk_and_a_member_does_not(acting, project, people):
    issue = _item(project, people["member"])
    url = f"{_base(project)}/bulk-delete-issues/"

    assert acting("member").delete(url, {"issue_ids": [str(issue.id)]}, format="json").status_code == 403
    assert acting("manager").delete(url, {"issue_ids": [str(issue.id)]}, format="json").status_code == 200
    assert not Issue.objects.filter(pk=issue.pk).exists()


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(("kind", "make"), [("modules", _module), ("cycles", _cycle)])
def test_only_a_manager_or_admin_deletes_a_module_or_cycle(acting, project, people, kind, make):
    own = make(project, people["member"])
    url = f"{_base(project)}/{kind}/{own.id}/"

    _refused(acting("member").delete(url))
    assert acting("manager").delete(url).status_code == status.HTTP_204_NO_CONTENT


# cancel


@pytest.mark.contract
@pytest.mark.django_db
def test_only_a_manager_or_admin_cancels_or_restores_a_work_item(acting, project, people, states):
    issue = _item(project, people["member"])
    url = f"{_base(project)}/issues/{issue.id}/"
    to = lambda name: {"state_id": str(states[name].id)}  # noqa: E731

    _refused(acting("member").patch(url, to("cancelled"), format="json"))
    assert acting("member").patch(url, to("started"), format="json").status_code == 204
    assert acting("manager").patch(url, to("cancelled"), format="json").status_code == 204
    _refused(acting("member").patch(url, to("backlog"), format="json"))
    assert acting("manager").patch(url, to("backlog"), format="json").status_code == 204


@pytest.mark.contract
@pytest.mark.django_db
def test_a_member_does_not_create_a_cancelled_work_item(acting, project, states):
    url = f"{_base(project)}/issues/"
    payload = {"name": "dead on arrival", "state_id": str(states["cancelled"].id)}

    _refused(acting("member").post(url, payload, format="json"))
    assert acting("manager").post(url, payload, format="json").status_code == 201


@pytest.mark.contract
@pytest.mark.django_db
def test_only_a_manager_or_admin_cancels_or_restores_a_module(acting, project, people):
    module = _module(project, people["member"])
    url = f"{_base(project)}/modules/{module.id}/"

    assert acting("member").patch(url, {"status": "in-progress"}, format="json").status_code == 200
    _refused(acting("member").patch(url, {"status": "cancelled"}, format="json"))
    assert acting("manager").patch(url, {"status": "cancelled"}, format="json").status_code == 200
    _refused(acting("member").patch(url, {"status": "planned"}, format="json"))
    assert acting("member").patch(url, {"name": "still editable"}, format="json").status_code == 200


# estimate


@pytest.mark.contract
@pytest.mark.django_db
def test_only_a_manager_or_admin_estimates_a_work_item(acting, project, people, states):
    point = _point(project)
    issue = _item(project, people["member"])
    url = f"{_base(project)}/issues/{issue.id}/"

    _refused(acting("member").patch(url, {"estimate_point": str(point.id)}, format="json"))
    _refused(
        acting("member").post(
            f"{_base(project)}/issues/", {"name": "new", "estimate_point": str(point.id)}, format="json"
        )
    )
    assert acting("manager").patch(url, {"estimate_point": str(point.id)}, format="json").status_code == 204
    # sending the estimate it already has is not estimating
    unchanged = {"estimate_point": str(point.id), "priority": "high"}
    assert acting("member").patch(url, unchanged, format="json").status_code == 204


@pytest.mark.contract
@pytest.mark.django_db
def test_a_member_does_not_set_a_further_estimate(acting, project, people):
    issue = _item(project, people["member"])
    extra = Estimate.objects.create(name="risk", type="categories", project=project, last_used=True)
    point = EstimatePoint.objects.create(estimate=extra, project=project, key=1, value="High")
    url = f"{_base(project)}/issues/{issue.id}/estimate-values/{extra.id}/"

    _refused(acting("member").put(url, {"estimate_point_id": str(point.id)}, format="json"))
    assert acting("manager").put(url, {"estimate_point_id": str(point.id)}, format="json").status_code == 200


@pytest.mark.contract
@pytest.mark.django_db
def test_only_an_admin_defines_estimate_systems(acting, project):
    url = f"{_base(project)}/estimates/"
    payload = {"estimate": {"name": "sizes", "type": "categories"}, "estimate_points": [{"key": 1, "value": "S"}]}

    for name in ("member", "manager"):
        assert acting(name).post(url, payload, format="json").status_code == 403
    assert acting("admin").post(url, payload, format="json").status_code == 200


# project wide actions stay with the admin


@pytest.mark.contract
@pytest.mark.django_db
def test_only_an_admin_archives_or_publishes_the_project(acting, project):
    for name in ("member", "manager"):
        assert acting(name).post(f"{_base(project)}/project-deploy-boards/", {}, format="json").status_code == 403
        assert acting(name).post(f"{_base(project)}/archive/").status_code == 403
    assert acting("admin").post(f"{_base(project)}/archive/").status_code == 200


@pytest.mark.contract
@pytest.mark.django_db
def test_a_manager_does_what_members_do_but_does_not_run_the_project(acting, project, people):
    assert acting("manager").post(f"{_base(project)}/issues/", {"name": "mine"}, format="json").status_code == 201
    assert acting("manager").post(f"{_base(project)}/modules/", {"name": "m"}, format="json").status_code == 201
    assert acting("manager").post(f"{_base(project)}/cycles/", {"name": "c"}, format="json").status_code == 201

    state = {"name": "Extra", "group": "backlog", "color": "#111111"}
    assert acting("manager").post(f"{_base(project)}/states/", state, format="json").status_code == 403
    member_row = ProjectMember.objects.get(project=project, member=people["member"])
    promote = acting("manager").patch(f"{_base(project)}/members/{member_row.id}/", {"role": ADMIN}, format="json")
    assert promote.status_code == 403


# admin powers a manager shares


@pytest.mark.contract
@pytest.mark.django_db
def test_a_manager_renames_a_work_item(acting, project, people):
    issue = _item(project, people["member"])
    url = f"{_base(project)}/issues/{issue.id}/"

    assert acting("member").patch(url, {"name": "nope"}, format="json").status_code == 403
    assert acting("manager").patch(url, {"name": "clearer"}, format="json").status_code == 204


@pytest.mark.contract
@pytest.mark.django_db
def test_a_manager_accepts_intake(acting, project, people):
    issue = _item(project, people["guest"])
    intake = Intake.objects.create(name="inbox", project=project, is_default=True)
    IntakeIssue.objects.create(intake=intake, issue=issue, project=project)
    url = f"{_base(project)}/intake-issues/{issue.id}/"

    response = acting("manager").patch(url, {"status": 1}, format="json")
    assert response.status_code == 200, response.data
    assert IntakeIssue.objects.get(issue=issue).status == 1


@pytest.mark.contract
@pytest.mark.django_db
def test_a_manager_corrects_another_members_time_log(acting, project, people):
    issue = _item(project, people["member"])
    log = IssueWorklog.objects.create(
        issue=issue,
        project=project,
        workspace=project.workspace,
        user=people["member"],
        duration_seconds=3600,
        start_time=timezone.now(),
    )

    response = acting("manager").delete(f"{_base(project)}/issues/{issue.id}/time-logs/{log.id}/")
    assert response.status_code < 300, response.data


# assigning the role


def _set_role(client, project, user, role):
    row = ProjectMember.objects.get(project=project, member=user)
    return client.patch(f"{_base(project)}/members/{row.id}/", {"role": role}, format="json")


@pytest.mark.contract
@pytest.mark.django_db
def test_an_admin_makes_a_member_a_manager(acting, project, people):
    response = _set_role(acting("admin"), project, people["member"], MANAGER)

    assert response.status_code == 200, response.data
    assert ProjectMember.objects.get(project=project, member=people["member"]).role == MANAGER


@pytest.mark.contract
@pytest.mark.django_db
def test_a_workspace_guest_cannot_be_a_manager(acting, project, people):
    assert _set_role(acting("admin"), project, people["guest"], MANAGER).status_code == 400


# the plan


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_role_in_the_plan_the_earlier_rules_apply(acting, project, people, states):
    _restrict_plan()
    own = _item(project, people["member"])
    url = f"{_base(project)}/issues/{own.id}/"

    cancel = {"state_id": str(states["cancelled"].id)}
    assert acting("member").patch(url, cancel, format="json").status_code == 204
    assert acting("member").delete(url).status_code == 204
    # an existing manager is just a member
    theirs = _item(project, people["member"])
    assert acting("manager").delete(f"{_base(project)}/issues/{theirs.id}/").status_code == 403
    assert _set_role(acting("admin"), project, people["member"], MANAGER).status_code == 403
