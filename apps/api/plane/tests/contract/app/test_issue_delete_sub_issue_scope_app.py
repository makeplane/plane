# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Deleting a work item only takes down the sub-work items its deleter may delete.

Members can set the parent of any work item and may delete the ones they created, and deleting an
item soft-deletes its whole sub-work-item tree. A member could therefore nest other people's work
items under their own and delete them all with one DELETE.
"""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.celery import app as celery_app
from plane.db.models import Issue, Project, ProjectMember, State, User, WorkspaceMember


@pytest.fixture(autouse=True)
def _run_cascade_in_process():
    """The delete cascade is a Celery task sent on commit; run it in-process and keep the activity task out."""
    original = (celery_app.conf.task_always_eager, celery_app.conf.task_eager_propagates)
    celery_app.conf.task_always_eager, celery_app.conf.task_eager_propagates = True, True
    with (
        mock.patch("plane.app.views.issue.base.issue_activity"),
        mock.patch("plane.api.views.issue.issue_activity"),
    ):
        yield
    celery_app.conf.task_always_eager, celery_app.conf.task_eager_propagates = original


@pytest.fixture
def project(db, workspace):
    return Project.objects.create(name="Delete", identifier="DEL", workspace=workspace)


@pytest.fixture
def state(project):
    return State.objects.create(
        name="Todo", group="backlog", default=True, project=project, workspace=project.workspace
    )


def make_user(workspace, project, role):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"u-{unique}@plane.so", username=f"u_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
    return user


def make_issue(project, state, creator, parent=None):
    issue = Issue.objects.create(name="Item", project=project, workspace=project.workspace, state=state, parent=parent)
    # created_by is reset from the request user on save
    Issue.objects.filter(id=issue.id).update(created_by=creator)
    return issue


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def delete_url(project, issue):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{issue.id}/"


def alive(issue):
    return Issue.objects.filter(id=issue.id).exists()


@pytest.mark.contract
@pytest.mark.django_db
class TestIssueDeleteSubIssueScope:
    def test_member_delete_keeps_other_peoples_sub_issues(
        self, workspace, project, state, django_capture_on_commit_callbacks
    ):
        attacker = make_user(workspace, project, role=15)
        victim = make_user(workspace, project, role=15)
        mine = make_issue(project, state, attacker)
        own_child = make_issue(project, state, attacker, parent=mine)
        foreign = make_issue(project, state, victim, parent=mine)
        foreign_under_own = make_issue(project, state, victim, parent=own_child)
        foreign_child = make_issue(project, state, victim, parent=foreign)

        with django_capture_on_commit_callbacks(execute=True):
            response = client_for(attacker).delete(delete_url(project, mine))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not alive(mine) and not alive(own_child)
        for kept in (foreign, foreign_under_own, foreign_child):
            assert alive(kept)
        assert Issue.objects.get(id=foreign.id).parent_id is None
        assert Issue.objects.get(id=foreign_under_own.id).parent_id is None
        assert Issue.objects.get(id=foreign_child.id).parent_id == foreign.id

    def test_admin_delete_still_removes_the_sub_issues(
        self, workspace, project, state, django_capture_on_commit_callbacks
    ):
        admin = make_user(workspace, project, role=20)
        author = make_user(workspace, project, role=15)
        parent = make_issue(project, state, author)
        child = make_issue(project, state, author, parent=parent)

        with django_capture_on_commit_callbacks(execute=True):
            response = client_for(admin).delete(delete_url(project, parent))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not alive(parent) and not alive(child)

    def test_v1_creator_delete_keeps_other_peoples_sub_issues(
        self, api_key_client, create_user, workspace, project, state, django_capture_on_commit_callbacks
    ):
        ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=15)
        victim = make_user(workspace, project, role=15)
        mine = make_issue(project, state, create_user)
        foreign = make_issue(project, state, victim, parent=mine)

        with django_capture_on_commit_callbacks(execute=True):
            response = api_key_client.delete(
                f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/issues/{mine.id}/"
            )

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not alive(mine) and alive(foreign)
