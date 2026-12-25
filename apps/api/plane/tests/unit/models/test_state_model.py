# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.db.models import Issue, State
from plane.tests.factories import ProjectFactory


@pytest.fixture
def project(workspace):
    return ProjectFactory(workspace=workspace, identifier="SG")


@pytest.mark.unit
@pytest.mark.django_db
class TestStateGroupChange:
    """Moving a state to another group keeps its work items' completed_at in step."""

    def test_leaving_completed_group_clears_completed_at(self, project):
        state = State.objects.create(name="Verified", color="#46A758", group="completed", project=project)
        issue = Issue.objects.create(name="Done item", project=project, state=state)
        assert issue.completed_at is not None

        state.group = "started"
        state.save()

        issue.refresh_from_db()
        assert issue.completed_at is None

    def test_entering_completed_group_sets_completed_at(self, project):
        state = State.objects.create(name="Review", color="#F59E0B", group="started", project=project)
        issue = Issue.objects.create(name="Open item", project=project, state=state)
        assert issue.completed_at is None

        state.group = "completed"
        state.save()

        issue.refresh_from_db()
        assert issue.completed_at is not None

    def test_other_state_edits_keep_completed_at(self, project):
        state = State.objects.create(name="Verified", color="#46A758", group="completed", project=project)
        issue = Issue.objects.create(name="Done item", project=project, state=state)
        completed_at = issue.completed_at

        state.name = "Shipped"
        state.save()

        issue.refresh_from_db()
        assert issue.completed_at == completed_at
