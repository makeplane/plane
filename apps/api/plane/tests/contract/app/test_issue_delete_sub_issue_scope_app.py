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
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.bgtasks.deletion_task import soft_delete_related_objects
from plane.celery import app as celery_app
from plane.db.models import (
    DraftIssue,
    Intake,
    IntakeIssue,
    Issue,
    Project,
    ProjectMember,
    State,
    TaskOutbox,
    User,
    WorkspaceMember,
)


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
    return Project.objects.create(name="Delete", identifier="DEL", workspace=workspace, intake_view=True)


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


def make_draft(project, creator, parent):
    draft = DraftIssue(name="Draft", project=project, workspace=project.workspace, parent=parent)
    draft.save(created_by_id=creator.id)
    return draft


def make_intake_issue(project, creator):
    triage, _ = State.all_state_objects.get_or_create(
        name="Triage", group="triage", project=project, workspace=project.workspace
    )
    intake, _ = Intake.objects.get_or_create(name="Intake", project=project, workspace=project.workspace)
    issue = make_issue(project, triage, creator)
    IntakeIssue.objects.create(intake=intake, issue=issue, project=project, workspace=project.workspace, status=-2)
    return issue


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def delete_url(project, issue):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{issue.id}/"


def intake_delete_url(api, project, issue):
    return f"{api}/workspaces/{project.workspace.slug}/projects/{project.id}/intake-issues/{issue.id}/"


def run_queued_cascades():
    """Run the cascades waiting in the outbox outside the request, as the worker does."""
    entries = list(TaskOutbox.objects.filter(task_name=soft_delete_related_objects.name))
    assert entries
    for entry in entries:
        soft_delete_related_objects(*entry.task_args, **entry.task_kwargs)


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

    @pytest.mark.parametrize("api", ["/api", "/api/v1"])
    def test_member_intake_delete_keeps_other_peoples_sub_issues(
        self, api, workspace, project, state, django_capture_on_commit_callbacks
    ):
        member = make_user(workspace, project, role=15)
        other = make_user(workspace, project, role=15)
        mine = make_intake_issue(project, member)
        own_child = make_issue(project, state, member, parent=mine)
        foreign = make_issue(project, state, other, parent=mine)
        foreign_under_own = make_issue(project, state, other, parent=own_child)
        foreign_child = make_issue(project, state, other, parent=foreign)

        with django_capture_on_commit_callbacks(execute=True):
            response = client_for(member).delete(intake_delete_url(api, project, mine))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not alive(mine) and not alive(own_child)
        for kept in (foreign, foreign_under_own, foreign_child):
            assert alive(kept)
        assert Issue.objects.get(id=foreign.id).parent_id is None
        assert Issue.objects.get(id=foreign_under_own.id).parent_id is None
        assert Issue.objects.get(id=foreign_child.id).parent_id == foreign.id

    @pytest.mark.parametrize("api", ["/api", "/api/v1"])
    @pytest.mark.parametrize("project_role, workspace_role", [(20, 15), (15, 20)])
    def test_admin_intake_delete_still_removes_the_sub_issues(
        self, api, project_role, workspace_role, workspace, project, state, django_capture_on_commit_callbacks
    ):
        admin = make_user(workspace, project, role=project_role)
        WorkspaceMember.objects.filter(workspace=workspace, member=admin).update(role=workspace_role)
        author = make_user(workspace, project, role=15)
        parent = make_intake_issue(project, author)
        child = make_issue(project, state, author, parent=parent)

        with django_capture_on_commit_callbacks(execute=True):
            response = client_for(admin).delete(intake_delete_url(api, project, parent))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not alive(parent) and not alive(child)

    @pytest.mark.parametrize("intake", [False, True], ids=["work-item", "intake"])
    @pytest.mark.parametrize("api", ["/api", "/api/v1"])
    def test_background_cascade_only_takes_the_deleters_own_sub_issues(self, api, intake, workspace, project, state):
        member = make_user(workspace, project, role=15)
        other = make_user(workspace, project, role=15)
        mine = make_intake_issue(project, member) if intake else make_issue(project, state, member)
        own_child = make_issue(project, state, member, parent=mine)
        own_grandchild = make_issue(project, state, member, parent=own_child)
        foreign = make_issue(project, state, other)
        url = intake_delete_url(api, project, mine) if intake else f"{api}{delete_url(project, mine)[len('/api') :]}"

        response = client_for(member).delete(url)
        assert response.status_code == status.HTTP_204_NO_CONTENT

        # The cascade follows the tree as it is when the task runs
        Issue.objects.filter(id=foreign.id).update(parent=own_child)
        attached_at = timezone.now()
        run_queued_cascades()

        assert not alive(own_child) and not alive(own_grandchild)
        assert alive(foreign)
        foreign.refresh_from_db()
        assert foreign.parent_id is None
        assert foreign.updated_at > attached_at

    @pytest.mark.parametrize("intake", [False, True], ids=["work-item", "intake"])
    @pytest.mark.parametrize("api", ["/api", "/api/v1"])
    def test_background_cascade_keeps_other_peoples_drafts(self, api, intake, workspace, project, state):
        member = make_user(workspace, project, role=15)
        other = make_user(workspace, project, role=15)
        mine = make_intake_issue(project, member) if intake else make_issue(project, state, member)
        own_child = make_issue(project, state, member, parent=mine)
        foreign = make_issue(project, state, other, parent=mine)
        own_drafts = [make_draft(project, member, parent) for parent in (mine, own_child)]
        foreign_drafts = [make_draft(project, other, parent) for parent in (mine, own_child)]
        draft_under_foreign = make_draft(project, other, foreign)
        url = intake_delete_url(api, project, mine) if intake else f"{api}{delete_url(project, mine)[len('/api') :]}"
        deleted_at = timezone.now()

        response = client_for(member).delete(url)
        assert response.status_code == status.HTTP_204_NO_CONTENT
        run_queued_cascades()

        for kept in (foreign, *foreign_drafts):
            kept.refresh_from_db()
            assert kept.deleted_at is None
            assert kept.parent_id is None
            assert kept.updated_at > deleted_at
        draft_under_foreign.refresh_from_db()
        assert draft_under_foreign.deleted_at is None
        assert draft_under_foreign.parent_id == foreign.id
        assert not DraftIssue.objects.filter(id__in=[draft.id for draft in own_drafts]).exists()

    def test_admin_delete_still_removes_the_drafts_under_it(
        self, workspace, project, state, django_capture_on_commit_callbacks
    ):
        admin = make_user(workspace, project, role=20)
        author = make_user(workspace, project, role=15)
        parent = make_issue(project, state, author)
        draft = make_draft(project, author, parent)

        with django_capture_on_commit_callbacks(execute=True):
            response = client_for(admin).delete(delete_url(project, parent))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not DraftIssue.objects.filter(id=draft.id).exists()
