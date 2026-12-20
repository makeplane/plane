# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Configurable capabilities enforced in the app API (role-access-control design, Task 5)."""

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.db.models import (
    InstanceAccessPolicy,
    Issue,
    Project,
    ProjectMember,
    State,
    StateGroup,
    User,
    WorkspaceAccessPolicy,
    WorkspaceMember,
)
from plane.utils import access_policy
from plane.utils.access_policy import Capability

ADMIN, MANAGER, MEMBER, GUEST = 20, 18, 15, 5


def _state(project, name, group, default=False):
    return State.objects.create(
        name=name, group=group, color="#000000", project=project, workspace=project.workspace, default=default
    )


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: True)


@pytest.fixture
def flag_off(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: False)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Matrix", identifier="MX", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=ADMIN)
    _state(project, "Backlog", StateGroup.BACKLOG, default=True)
    return project


@pytest.fixture
def people(workspace, project):
    created = {}
    for name, role in [("manager", MANAGER), ("member", MEMBER), ("guest", GUEST)]:
        user = User.objects.create(email=f"{name}-matrix@plane.so", username=f"{name}-matrix", display_name=name)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=GUEST if role == GUEST else MEMBER)
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
        created[name] = user
    return created


@pytest.fixture
def acting(api_client, people, create_user):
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


def _instance(capability, role, allowed):
    InstanceAccessPolicy.objects.create(capability=capability, role=role, allowed=allowed)


def _workspace(workspace, capability, role, allowed):
    WorkspaceAccessPolicy.objects.create(workspace=workspace, capability=capability, role=role, allowed=allowed)


def _plan_lacks_manager_role():
    """An active flag no plan grants: the workspace does not have the manager role."""
    FeatureFlag.objects.update_or_create(code="project_manager_role", defaults={"name": "manager", "is_active": True})


@pytest.mark.contract
@pytest.mark.django_db
def test_ceiling_lets_a_member_delete_a_work_item(acting, project, people, flag_on):
    _instance(Capability.WORK_ITEM_DELETE, MEMBER, True)
    own = _item(project, people["member"])
    response = acting("member").delete(f"{_base(project)}/issues/{own.id}/")
    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not Issue.objects.filter(pk=own.pk).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_ceiling_lets_a_member_bulk_delete(acting, project, people, flag_on):
    _instance(Capability.WORK_ITEM_DELETE, MEMBER, True)
    issue = _item(project, people["member"])
    url = f"{_base(project)}/bulk-delete-issues/"
    response = acting("member").delete(url, {"issue_ids": [str(issue.id)]}, format="json")
    assert response.status_code == status.HTTP_200_OK
    assert not Issue.objects.filter(pk=issue.pk).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_workspace_restriction_refuses_a_manager(acting, project, people, workspace, flag_on):
    _workspace(workspace, Capability.WORK_ITEM_DELETE, MANAGER, False)
    theirs = _item(project, people["member"])
    response = acting("manager").delete(f"{_base(project)}/issues/{theirs.id}/")
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert Issue.objects.filter(pk=theirs.pk).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_flag_off_ignores_the_stored_rows(acting, project, people, flag_off):
    # Review Focus 3: with the flag off the matrix is ignored and the baseline applies.
    _instance(Capability.WORK_ITEM_DELETE, MEMBER, True)
    own = _item(project, people["member"])
    response = acting("member").delete(f"{_base(project)}/issues/{own.id}/")
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert Issue.objects.filter(pk=own.pk).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_restricted_guest_is_not_widened_by_the_ceiling(acting, project, people, flag_on):
    # Review Focus 4: a restricted guest (view-all off) sees only their own items, so a
    # role-level ceiling must not let them delete someone else's item.
    _instance(Capability.WORK_ITEM_DELETE, GUEST, True)
    theirs = _item(project, people["member"])
    response = acting("guest").delete(f"{_base(project)}/issues/{theirs.id}/")
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert Issue.objects.filter(pk=theirs.pk).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_unrestricted_guest_gets_the_ceiling_the_owner_set(acting, project, people, flag_on):
    # With guest view-all on, a guest sees every item, so the owner's ceiling applies to them.
    project.guest_view_all_features = True
    project.save()
    _instance(Capability.WORK_ITEM_DELETE, GUEST, True)
    theirs = _item(project, people["member"])
    response = acting("guest").delete(f"{_base(project)}/issues/{theirs.id}/")
    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not Issue.objects.filter(pk=theirs.pk).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_manager_acts_as_member_while_the_plan_lacks_the_role(acting, project, people, flag_on):
    # Review Focus 5: a stored manager row is ignored when the plan lacks the manager role.
    _plan_lacks_manager_role()
    _instance(Capability.WORK_ITEM_DELETE, MANAGER, True)
    theirs = _item(project, people["member"])
    response = acting("manager").delete(f"{_base(project)}/issues/{theirs.id}/")
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert Issue.objects.filter(pk=theirs.pk).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_ceiling_lets_a_member_rename_a_work_item(acting, project, people, flag_on):
    _instance(Capability.WORK_ITEM_RENAME, MEMBER, True)
    own = _item(project, people["member"], name="before")
    response = acting("member").patch(f"{_base(project)}/issues/{own.id}/", {"name": "after"}, format="json")
    assert response.status_code in (status.HTTP_200_OK, status.HTTP_204_NO_CONTENT), response.data
    own.refresh_from_db()
    assert own.name == "after"


@pytest.mark.contract
@pytest.mark.django_db
def test_ceiling_can_stop_a_member_creating_a_project(acting, workspace, people, flag_on):
    _instance(Capability.PROJECT_CREATE, MEMBER, False)
    url = f"/api/workspaces/{workspace.slug}/projects/"
    response = acting("member").post(url, {"name": "Blocked", "identifier": "BLK"}, format="json")
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert not Project.objects.filter(name="Blocked").exists()
