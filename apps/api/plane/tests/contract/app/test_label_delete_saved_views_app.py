# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Deleting a label removes it from the filters of saved views that use it."""

from unittest.mock import patch

import pytest
from rest_framework import status

from plane.db.models import IssueView, Label, Project, ProjectMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    with patch("plane.utils.cache.invalidate_cache_directly"):
        yield


@pytest.mark.contract
@pytest.mark.django_db
class TestLabelDeleteSavedViews:
    def test_deleted_label_is_removed_from_saved_view_filters(self, session_client, workspace, create_user):
        project = Project.objects.create(name="P", identifier="LD", workspace=workspace)
        ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
        billing = Label.objects.create(name="Billing", project=project, workspace=workspace)
        other = Label.objects.create(name="Other", project=project, workspace=workspace)

        only_billing = IssueView.objects.create(
            name="Billing only",
            project=project,
            workspace=workspace,
            owned_by=create_user,
            rich_filters={"label_id__in": str(billing.id)},
        )
        mixed = IssueView.objects.create(
            name="Mixed",
            project=project,
            workspace=workspace,
            owned_by=create_user,
            rich_filters={
                "and": [
                    {"state_group__in": "started"},
                    {"label_id__in": f"{billing.id},{other.id}"},
                ]
            },
            filters={"labels": [str(billing.id), str(other.id)]},
        )
        untouched = IssueView.objects.create(
            name="Other only",
            project=project,
            workspace=workspace,
            owned_by=create_user,
            rich_filters={"label_id__in": str(other.id)},
        )

        r = session_client.delete(f"/api/workspaces/{workspace.slug}/projects/{project.id}/issue-labels/{billing.id}/")
        assert r.status_code == status.HTTP_204_NO_CONTENT

        only_billing.refresh_from_db()
        mixed.refresh_from_db()
        untouched.refresh_from_db()
        assert only_billing.rich_filters == {}
        assert mixed.rich_filters == {
            "and": [
                {"state_group__in": "started"},
                {"label_id__in": str(other.id)},
            ]
        }
        assert mixed.filters["labels"] == [str(other.id)]
        assert untouched.rich_filters == {"label_id__in": str(other.id)}
