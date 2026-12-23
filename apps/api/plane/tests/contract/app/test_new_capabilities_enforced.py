# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The ten capabilities of the 2026-12-23 design, enforced in the app and external APIs.

Each one is checked both ways: the baseline is what the role could do before, and a matrix row
changes the answer.
"""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    APIToken,
    Cycle,
    InstanceAccessPolicy,
    Issue,
    Label,
    Module,
    Page,
    Project,
    ProjectMember,
    ProjectPage,
    State,
    StateGroup,
    User,
    WorkspaceAccessPolicy,
    WorkspaceMember,
)
from plane.utils import access_policy
from plane.utils.access_policy import Capability

ADMIN, MANAGER, MEMBER, GUEST = 20, 18, 15, 5


@pytest.fixture(autouse=True)
def quiet_tasks(monkeypatch):
    """The activity and export tasks need a broker; only the permission answer matters here."""
    from celery.app.task import Task

    monkeypatch.setattr(Task, "delay", lambda self, *args, **kwargs: None)
    monkeypatch.setattr(Task, "apply_async", lambda self, *args, **kwargs: None)


@pytest.fixture
def matrix_on(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: True)


@pytest.fixture
def matrix_off(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: False)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Caps", identifier="CP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=ADMIN)
    State.objects.create(
        name="Done", group=StateGroup.COMPLETED, color="#000000", project=project, workspace=workspace, default=True
    )
    return project


def _user(workspace, name, workspace_role):
    user = User.objects.create(email=f"{name}-caps@plane.so", username=f"{name}-caps", display_name=name)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=workspace_role)
    return user


@pytest.fixture
def people(workspace, project):
    created = {}
    for name, role in [("manager", MANAGER), ("member", MEMBER), ("guest", GUEST)]:
        user = _user(workspace, name, GUEST if role == GUEST else MEMBER)
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
        created[name] = user
    return created


@pytest.fixture
def acting(people, create_user):
    def _acting(name):
        client = APIClient()
        client.force_authenticate(user=create_user if name == "admin" else people[name])
        return client

    return _acting


def _grant(capability, role):
    InstanceAccessPolicy.objects.create(capability=capability, role=role, allowed=True)


def _restrict(workspace, capability, role):
    WorkspaceAccessPolicy.objects.create(workspace=workspace, capability=capability, role=role, allowed=False)


def _ws(project):
    return f"/api/workspaces/{project.workspace.slug}"


def _base(project):
    return f"{_ws(project)}/projects/{project.id}"


def _owner(project):
    return ProjectMember.objects.get(project=project, role=ADMIN).member


def _tag():
    return uuid4().hex[:8]


def _cycle(project):
    return Cycle.objects.create(name=_tag(), project=project, workspace=project.workspace, owned_by=_owner(project))


def _module(project):
    return Module.objects.create(name=_tag(), project=project, workspace=project.workspace)


def _issue(project):
    issue = Issue(
        name="done work", project=project, workspace=project.workspace, state=State.objects.get(project=project)
    )
    issue.save(created_by_id=_owner(project).id)
    return issue


def _page(project, owner):
    page = Page.objects.create(name="P", workspace=project.workspace, owned_by=owner, access=0)
    ProjectPage.objects.create(page=page, project=project, workspace=project.workspace)
    return page


# Each action: build the request for a role. It returns the response of one attempt.
def delete_cycle(client, project, name):
    return client.delete(f"{_base(project)}/cycles/{_cycle(project).id}/")


def delete_module(client, project, name):
    return client.delete(f"{_base(project)}/modules/{_module(project).id}/")


def archive_item(client, project, name):
    return client.post(f"{_base(project)}/issues/{_issue(project).id}/archive/")


def unarchive_item(client, project, name):
    issue = _issue(project)
    Issue.objects.filter(pk=issue.pk).update(archived_at=timezone.now().date() - timedelta(days=1))
    return client.delete(f"{_base(project)}/issues/{issue.id}/archive/")


def bulk_archive(client, project, name):
    return client.post(
        f"{_base(project)}/bulk-archive-issues/", {"issue_ids": [str(_issue(project).id)]}, format="json"
    )


def create_page(client, project, name):
    return client.post(f"{_base(project)}/pages/", {"name": "new"}, format="json")


def create_label(client, project, name):
    return client.post(f"{_base(project)}/issue-labels/", {"name": _tag()}, format="json")


def rename_label(client, project, name):
    label = Label.objects.create(name=_tag(), project=project, workspace=project.workspace)
    return client.patch(f"{_base(project)}/issue-labels/{label.id}/", {"name": _tag()}, format="json")


def delete_label(client, project, name):
    label = Label.objects.create(name=_tag(), project=project, workspace=project.workspace)
    return client.delete(f"{_base(project)}/issue-labels/{label.id}/")


def create_state(client, project, name):
    return client.post(
        f"{_base(project)}/states/", {"name": _tag(), "color": "#111111", "group": "started"}, format="json"
    )


def create_estimate(client, project, name):
    body = {"estimate": {"name": _tag(), "type": "points"}, "estimate_points": [{"key": 1, "value": "1"}]}
    return client.post(f"{_base(project)}/estimates/", body, format="json")


def create_team(client, project, name):
    return client.post(f"{_ws(project)}/teams/", {"name": _tag()}, format="json")


def export_items(client, project, name):
    return client.post(f"{_ws(project)}/export-issues/", {"provider": "csv"}, format="json")


def export_analytics(client, project, name):
    body = {"x_axis": "priority", "y_axis": "issue_count"}
    return client.post(f"{_ws(project)}/export-analytics/", body, format="json")


def export_activity(client, project, name):
    user = ProjectMember.objects.get(project=project, role=ADMIN).member
    return client.post(f"{_ws(project)}/user-activity/{user.id}/export/", {"date": "2026-01-01"}, format="json")


# (action, capability, a role that may not by default, a role that may by default)
CASES = [
    (delete_cycle, Capability.CYCLE_DELETE, "member", "manager"),
    (delete_module, Capability.MODULE_DELETE, "member", "manager"),
    (archive_item, Capability.WORK_ITEM_ARCHIVE, "guest", "member"),
    (unarchive_item, Capability.WORK_ITEM_ARCHIVE, "guest", "member"),
    (bulk_archive, Capability.WORK_ITEM_ARCHIVE, "guest", "member"),
    (create_page, Capability.PAGE_CREATE, "guest", "member"),
    (create_label, Capability.LABEL_MANAGE, "member", "admin"),
    (rename_label, Capability.LABEL_MANAGE, "member", "admin"),
    (delete_label, Capability.LABEL_MANAGE, "member", "admin"),
    (create_state, Capability.STATE_MANAGE, "member", "admin"),
    (create_estimate, Capability.ESTIMATE_MANAGE, "member", "admin"),
    (create_team, Capability.TEAM_MANAGE, "member", "admin"),
    (export_items, Capability.DATA_EXPORT, "guest", "member"),
    (export_analytics, Capability.DATA_EXPORT, "guest", "member"),
    (export_activity, Capability.DATA_EXPORT, "guest", "member"),
]
IDS = [case[0].__name__ for case in CASES]
ROLE_NUMBER = {"manager": MANAGER, "member": MEMBER, "guest": GUEST}


def _refused(response):
    return response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
@pytest.mark.parametrize("action, capability, refused, allowed", CASES, ids=IDS)
def test_baseline_is_unchanged(acting, project, people, matrix_off, action, capability, refused, allowed):
    no = action(acting(refused), project, refused)
    assert _refused(no), (no.status_code, getattr(no, "data", None))
    yes = action(acting(allowed), project, allowed)
    assert not _refused(yes), (yes.status_code, getattr(yes, "data", None))
    assert yes.status_code < 400, (yes.status_code, getattr(yes, "data", None))


@pytest.mark.django_db
@pytest.mark.parametrize("action, capability, refused, allowed", CASES, ids=IDS)
def test_a_granted_row_opens_it(acting, project, people, matrix_on, action, capability, refused, allowed):
    _grant(capability, ROLE_NUMBER[refused])
    # a restricted guest is never granted a role capability, so this is about one who sees everything
    Project.objects.filter(pk=project.pk).update(guest_view_all_features=True)

    response = action(acting(refused), project, refused)

    assert response.status_code < 400, (response.status_code, getattr(response, "data", None))


@pytest.mark.django_db
@pytest.mark.parametrize(
    "action, capability, refused, allowed",
    [case for case in CASES if case[3] != "admin"],
    ids=[case[0].__name__ for case in CASES if case[3] != "admin"],
)
def test_a_workspace_row_closes_it(acting, project, people, workspace, matrix_on, action, capability, refused, allowed):
    _restrict(workspace, capability, ROLE_NUMBER[allowed])

    response = action(acting(allowed), project, allowed)

    assert _refused(response), (response.status_code, getattr(response, "data", None))


@pytest.mark.django_db
def test_a_restricted_guest_is_not_granted_archiving(acting, project, people, matrix_on):
    _grant(Capability.WORK_ITEM_ARCHIVE, GUEST)

    assert _refused(archive_item(acting("guest"), project, "guest"))
    assert _refused(bulk_archive(acting("guest"), project, "guest"))


@pytest.mark.django_db
def test_duplicating_a_page_needs_page_create(acting, project, people, workspace, matrix_on):
    _restrict(workspace, Capability.PAGE_CREATE, MEMBER)
    own = _page(project, people["member"])

    response = acting("member").post(f"{_base(project)}/pages/{own.id}/duplicate/")

    assert _refused(response), (response.status_code, response.data)


# -- project members --------------------------------------------------------------------------


def _add(client, project, user, role):
    return client.post(
        f"{_base(project)}/members/",
        {"members": [{"member_id": str(user.id), "role": role, "rate_exempt": True}]},
        format="json",
    )


def _membership(project, user):
    return ProjectMember.objects.get(project=project, member=user)


@pytest.fixture
def newcomer(workspace):
    return _user(workspace, "newcomer", MEMBER)


@pytest.mark.django_db
def test_members_are_managed_by_admins_by_default(acting, project, people, newcomer, matrix_off):
    assert _refused(_add(acting("manager"), project, newcomer, GUEST))
    assert _add(acting("admin"), project, newcomer, MEMBER).status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
def test_a_granted_manager_adds_and_removes_lower_roles_only(acting, project, people, newcomer, matrix_on):
    _grant(Capability.PROJECT_MEMBERS_MANAGE, MANAGER)

    assert _refused(_add(acting("manager"), project, newcomer, ADMIN))
    assert _refused(_add(acting("manager"), project, newcomer, MANAGER))
    assert _add(acting("manager"), project, newcomer, MEMBER).status_code == status.HTTP_201_CREATED

    client = acting("manager")
    owner = _membership(project, _owner(project))
    assert client.delete(f"{_base(project)}/members/{owner.id}/").status_code >= 400
    added = _membership(project, newcomer)
    assert client.delete(f"{_base(project)}/members/{added.id}/").status_code == status.HTTP_204_NO_CONTENT


@pytest.mark.django_db
def test_a_granted_member_cannot_change_an_existing_role(acting, project, people, matrix_on):
    """Adding someone who is already in the project would rewrite their role."""
    _grant(Capability.PROJECT_MEMBERS_MANAGE, MEMBER)

    response = _add(acting("member"), project, people["manager"], GUEST)

    assert _refused(response), (response.status_code, response.data)
    assert _membership(project, people["manager"]).role == MANAGER


@pytest.mark.django_db
def test_changing_a_role_stays_with_admins(acting, project, people, matrix_on):
    _grant(Capability.PROJECT_MEMBERS_MANAGE, MANAGER)
    target = _membership(project, people["member"])

    response = acting("manager").patch(f"{_base(project)}/members/{target.id}/", {"role": GUEST}, format="json")

    assert _refused(response)


# -- external API -----------------------------------------------------------------------------


@pytest.fixture
def external(people, create_user):
    def _external(name):
        user = create_user if name == "admin" else people[name]
        token, _ = APIToken.objects.get_or_create(user=user, label=name, defaults={"token": f"token-{name}-caps"})
        client = APIClient()
        client.credentials(HTTP_X_API_KEY=token.token)
        return client

    return _external


def _v1(project):
    return f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}"


def external_state(client, project, name):
    return client.post(f"{_v1(project)}/states/", {"name": f"x-{name}", "color": "#222222"}, format="json")


def external_label(client, project, name):
    return client.post(f"{_v1(project)}/labels/", {"name": f"x-{name}"}, format="json")


def external_member(client, project, name):
    user = _user(project.workspace, f"ext-{_tag()}", GUEST)
    return client.post(f"{_v1(project)}/project-members/", {"member": str(user.id), "role": GUEST}, format="json")


EXTERNAL = [
    (external_state, Capability.STATE_MANAGE),
    (external_label, Capability.LABEL_MANAGE),
    (external_member, Capability.PROJECT_MEMBERS_MANAGE),
]


@pytest.mark.django_db
@pytest.mark.parametrize("action, capability", EXTERNAL, ids=[c[0].__name__ for c in EXTERNAL])
def test_external_api_keeps_its_rules_while_the_matrix_is_off(external, project, matrix_off, action, capability):
    _grant(capability, MEMBER)

    assert _refused(action(external("member"), project, "member"))
    assert action(external("admin"), project, "admin").status_code < 400


@pytest.mark.django_db
@pytest.mark.parametrize("action, capability", EXTERNAL, ids=[c[0].__name__ for c in EXTERNAL])
def test_external_api_follows_the_matrix_when_on(external, project, matrix_on, action, capability):
    assert _refused(action(external("member"), project, "member"))
    _grant(capability, MEMBER)

    response = action(external("member"), project, "member")

    assert response.status_code < 400, (response.status_code, response.data)


@pytest.mark.django_db
def test_external_cycle_delete_follows_the_matrix(external, project, matrix_on):
    cycle = _cycle(project)
    assert _refused(external("member").delete(f"{_v1(project)}/cycles/{cycle.id}/"))
    _grant(Capability.CYCLE_DELETE, MEMBER)

    response = external("member").delete(f"{_v1(project)}/cycles/{cycle.id}/")

    assert response.status_code == status.HTTP_204_NO_CONTENT, (response.status_code, response.data)


@pytest.mark.django_db
@pytest.mark.parametrize("name", ["member", "guest"])
def test_replacing_a_label_stays_with_admins(acting, project, people, matrix_off, name):
    """PUT is served by the DRF mixin with no check of its own, so the permission class must hold it."""
    label = Label.objects.create(name=_tag(), project=project, workspace=project.workspace)

    response = acting(name).put(f"{_base(project)}/issue-labels/{label.id}/", {"name": "taken"}, format="json")

    assert _refused(response), (response.status_code, response.data)
    assert Label.objects.get(pk=label.pk).name == label.name
