# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

"""Automatic state moves respect "blocked by", as a manual move does.

The state rollup and the auto close write a work item's state without the serializer, so they
ask the blocking rule themselves. A work item waiting on an open blocker keeps its state until
the blocker is resolved.
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from plane.bgtasks.issue_automation_task import close_old_issues
from plane.db.models import Issue, IssueRelation, Project, ProjectMember, State
from plane.utils.state_rollup import propagate_from_issue


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Auto", identifier="AUT", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def states(project):
    return {
        group: State.objects.create(name=group, color="#000000", group=group, project=project)
        for group in ("backlog", "unstarted", "started", "completed", "cancelled")
    }


def _block(waiting, blocker, project):
    IssueRelation.objects.create(
        issue=waiting,
        related_issue=blocker,
        relation_type="blocked_by",
        project=project,
        workspace=project.workspace,
    )


def _state_of(issue):
    issue.refresh_from_db()
    return issue.state.group


@pytest.mark.contract
@pytest.mark.django_db
def test_rollup_keeps_a_parent_blocked_by_an_open_item_until_the_blocker_is_resolved(project, states):
    parent = Issue.objects.create(name="P", project=project, state=states["started"])
    blocker = Issue.objects.create(name="B", project=project, state=states["unstarted"])
    _block(parent, blocker, project)
    child = Issue.objects.create(name="A", project=project, state=states["started"], parent=parent)

    Issue.objects.filter(pk=child.pk).update(state=states["completed"])
    propagate_from_issue(child.pk)
    assert _state_of(parent) == "started"

    Issue.objects.filter(pk=blocker.pk).update(state=states["completed"])
    propagate_from_issue(child.pk)
    assert _state_of(parent) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_auto_close_leaves_a_work_item_blocked_by_an_open_item_alone(project, states):
    project.close_in = 1
    project.default_state = states["completed"]
    project.save()
    old = timezone.now() - timedelta(days=90)
    waiting = Issue.objects.create(name="W", project=project, state=states["started"])
    blocker = Issue.objects.create(name="B", project=project, state=states["started"])
    free = Issue.objects.create(name="F", project=project, state=states["started"])
    _block(waiting, blocker, project)
    Issue.objects.filter(pk__in=[waiting.pk, free.pk]).update(updated_at=old)

    close_old_issues()

    assert _state_of(waiting) == "started"
    assert _state_of(free) == "completed"


@pytest.mark.contract
@pytest.mark.django_db
def test_finishing_the_blocker_lets_the_blocked_parent_complete(project, states):
    parent = Issue.objects.create(name="P", project=project, state=states["started"])
    blocker = Issue.objects.create(name="B", project=project, state=states["started"])
    _block(parent, blocker, project)
    child = Issue.objects.create(name="A", project=project, state=states["started"], parent=parent)

    child.state = states["completed"]
    child.save()
    assert _state_of(parent) == "started"

    blocker.state = states["completed"]
    blocker.save()
    assert _state_of(parent) == "completed"
