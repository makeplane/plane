# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.app.serializers import IssueCreateSerializer
from plane.db.models import Issue, Project


def _context(project, workspace):
    return {
        "project_id": project.id,
        "workspace_id": workspace.id,
        "default_assignee_id": None,
        "allow_triage_state": False,
    }


@pytest.mark.unit
class TestIssueProgressSerializer:
    @pytest.fixture
    def project(self, db, workspace):
        return Project.objects.create(name="Progress Project", identifier="PROG", workspace=workspace)

    @pytest.mark.django_db
    @pytest.mark.parametrize("value", [0, 20, 40, 60, 80, 100])
    def test_accepts_each_allowed_value_on_a_task(self, project, workspace, value):
        serializer = IssueCreateSerializer(
            data={"name": "Task", "progress": value}, context=_context(project, workspace)
        )

        assert serializer.is_valid(), serializer.errors
        assert serializer.validated_data["progress"] == value

    @pytest.mark.django_db
    @pytest.mark.parametrize("value", [10, 30, 90, 120, -20])
    def test_rejects_values_that_are_not_steps_of_twenty(self, project, workspace, value):
        serializer = IssueCreateSerializer(
            data={"name": "Task", "progress": value}, context=_context(project, workspace)
        )

        assert not serializer.is_valid()
        assert "progress" in serializer.errors

    @pytest.mark.django_db
    def test_rejects_progress_on_a_sub_work_item(self, project, workspace):
        parent = Issue.objects.create(name="Parent", project=project, workspace=workspace)

        serializer = IssueCreateSerializer(
            data={"name": "Sub", "parent_id": str(parent.id), "progress": 40},
            context=_context(project, workspace),
        )

        assert not serializer.is_valid()
        assert "progress" in serializer.errors

    @pytest.mark.django_db
    def test_accepts_zero_progress_on_a_sub_work_item(self, project, workspace):
        parent = Issue.objects.create(name="Parent", project=project, workspace=workspace)

        serializer = IssueCreateSerializer(
            data={"name": "Sub", "parent_id": str(parent.id), "progress": 0},
            context=_context(project, workspace),
        )

        assert serializer.is_valid(), serializer.errors

    @pytest.mark.django_db
    def test_update_rejects_moving_a_rated_task_under_a_parent(self, project, workspace):
        parent = Issue.objects.create(name="Parent", project=project, workspace=workspace)
        task = Issue.objects.create(name="Task", project=project, workspace=workspace, progress=60)

        serializer = IssueCreateSerializer(
            task,
            data={"parent_id": str(parent.id)},
            partial=True,
            context=_context(project, workspace),
        )

        assert not serializer.is_valid()
        assert "progress" in serializer.errors

    @pytest.mark.django_db
    def test_update_accepts_parent_when_progress_is_cleared_in_the_same_request(self, project, workspace):
        parent = Issue.objects.create(name="Parent", project=project, workspace=workspace)
        task = Issue.objects.create(name="Task", project=project, workspace=workspace, progress=60)

        serializer = IssueCreateSerializer(
            task,
            data={"parent_id": str(parent.id), "progress": 0},
            partial=True,
            context=_context(project, workspace),
        )

        assert serializer.is_valid(), serializer.errors

    @pytest.mark.django_db
    def test_new_work_item_defaults_to_zero_progress(self, project, workspace):
        issue = Issue.objects.create(name="Fresh", project=project, workspace=workspace)

        assert issue.progress == 0


@pytest.mark.unit
class TestIssueProgressFlagGate:
    """A non-zero rating is refused when the progress flag is active and the workspace has no access."""

    @pytest.fixture
    def project(self, db, workspace):
        return Project.objects.create(name="Gated Project", identifier="GATE", workspace=workspace)

    @pytest.fixture
    def active_flag(self, db):
        from plane.billing.models import FeatureFlag
        from plane.billing.services.entitlements import WORK_ITEM_PROGRESS_FLAG_CODE

        return FeatureFlag.objects.create(
            code=WORK_ITEM_PROGRESS_FLAG_CODE, name="Work item progress", limit_type="boolean", is_active=True
        )

    @pytest.mark.django_db
    def test_off_case_inactive_flag_lets_a_rating_through(self, project, workspace):
        serializer = IssueCreateSerializer(data={"name": "Task", "progress": 40}, context=_context(project, workspace))

        assert serializer.is_valid(), serializer.errors

    @pytest.mark.django_db
    def test_active_flag_without_access_refuses_a_new_rating(self, project, workspace, active_flag, monkeypatch):
        from plane.billing.services import entitlements

        monkeypatch.setattr(entitlements, "resolve_workspace_plan", lambda ws: None)

        serializer = IssueCreateSerializer(data={"name": "Task", "progress": 40}, context=_context(project, workspace))

        assert not serializer.is_valid()
        assert "progress" in serializer.errors

    @pytest.mark.django_db
    def test_active_flag_without_access_still_allows_clearing_to_zero(
        self, project, workspace, active_flag, monkeypatch
    ):
        from plane.billing.services import entitlements

        monkeypatch.setattr(entitlements, "resolve_workspace_plan", lambda ws: None)

        serializer = IssueCreateSerializer(data={"name": "Task", "progress": 0}, context=_context(project, workspace))

        assert serializer.is_valid(), serializer.errors

    @pytest.mark.django_db
    def test_active_flag_without_access_allows_echoing_the_stored_rating(
        self, project, workspace, active_flag, monkeypatch
    ):
        from plane.billing.services import entitlements

        task = Issue.objects.create(name="Task", project=project, workspace=workspace, progress=60)
        monkeypatch.setattr(entitlements, "resolve_workspace_plan", lambda ws: None)

        serializer = IssueCreateSerializer(
            task, data={"name": "Renamed", "progress": 60}, partial=True, context=_context(project, workspace)
        )

        assert serializer.is_valid(), serializer.errors
