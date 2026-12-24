# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Updating a work item writes only the fields of that update.

The views read a work item, then save it. Whatever another request saved in between must survive."""

import pytest

from plane.api.serializers import IssueSerializer
from plane.app.serializers import IssueCreateSerializer
from plane.db.models import Issue, Project, State
from plane.space.serializer.issue import IssueCreateSerializer as SpaceIssueCreateSerializer

SERIALIZERS = [IssueCreateSerializer, IssueSerializer, SpaceIssueCreateSerializer]


@pytest.fixture
def project(workspace, create_user):
    return Project.objects.create(name="P", identifier="P", workspace=workspace, created_by=create_user)


@pytest.fixture
def todo(project):
    return State.objects.create(name="Todo", color="#000000", group="unstarted", project=project, default=True)


@pytest.fixture
def done(project):
    return State.objects.create(name="Done", color="#000000", group="completed", project=project)


@pytest.fixture
def issue(project, todo):
    return Issue.objects.create(name="Old name", project=project, state=todo, priority="low")


def update(serializer_class, instance, data):
    context = {"project_id": instance.project_id, "workspace_id": instance.workspace_id}
    serializer = serializer_class(instance, data=data, partial=True, context=context)
    assert serializer.is_valid(), serializer.errors
    serializer.save()
    return Issue.objects.get(pk=instance.pk)


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.parametrize("serializer_class", SERIALIZERS)
class TestIssueUpdateConcurrentChanges:
    def test_keeps_changes_saved_after_the_work_item_was_read(self, serializer_class, issue, done):
        stale = Issue.objects.get(pk=issue.pk)
        other = Issue.objects.get(pk=issue.pk)
        other.state = done
        other.priority = "urgent"
        other.description_html = "<p>Theirs</p>"
        other.save()

        saved = update(serializer_class, stale, {"name": "New name"})

        assert saved.name == "New name"
        assert saved.state_id == done.id
        assert saved.completed_at is not None
        assert saved.priority == "urgent"
        assert saved.description_html == "<p>Theirs</p>"
        assert saved.description_stripped == "Theirs"

    def test_description_update_refreshes_the_stripped_text(self, serializer_class, issue):
        saved = update(serializer_class, issue, {"description_html": "<p>Mine</p>"})

        assert saved.description_stripped == "Mine"

    def test_state_update_sets_and_clears_completed_at(self, serializer_class, issue, todo, done):
        state_field = "state_id" if serializer_class is IssueCreateSerializer else "state"

        completed = update(serializer_class, issue, {state_field: str(done.id)})
        assert completed.completed_at is not None

        reopened = update(serializer_class, completed, {state_field: str(todo.id)})
        assert reopened.completed_at is None

    def test_resending_the_same_state_keeps_completed_at_in_step(self, serializer_class, issue, todo, done):
        state_field = "state_id" if serializer_class is IssueCreateSerializer else "state"

        stale = Issue.objects.get(pk=issue.pk)
        completed = update(serializer_class, Issue.objects.get(pk=issue.pk), {state_field: str(done.id)})
        reopened = update(serializer_class, stale, {state_field: str(todo.id)})
        assert reopened.state_id == todo.id
        assert reopened.completed_at is None

        saved = update(serializer_class, completed, {state_field: str(done.id)})
        assert saved.state_id == done.id
        assert saved.completed_at == completed.completed_at

    def test_update_records_when_it_happened(self, serializer_class, issue):
        before = issue.updated_at

        assert update(serializer_class, issue, {"name": "New name"}).updated_at > before

    def test_work_item_without_a_state_gets_the_default_one(self, serializer_class, issue, todo):
        Issue.objects.filter(pk=issue.pk).update(state=None)

        assert update(serializer_class, Issue.objects.get(pk=issue.pk), {"name": "New name"}).state_id == todo.id


@pytest.mark.unit
@pytest.mark.django_db
def test_timestamp_only_save_keeps_a_state_assigned_meanwhile(issue, done):
    Issue.objects.filter(pk=issue.pk).update(state=None)
    stale = Issue.objects.get(pk=issue.pk)
    Issue.objects.filter(pk=issue.pk).update(state=done)

    stale.save(update_fields=["updated_at"])

    assert Issue.objects.get(pk=issue.pk).state_id == done.id
