# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from rest_framework import status

from plane.db.models import Project, ProjectIdentifier


@pytest.mark.contract
class TestProjectCreateIdentifier:
    @pytest.mark.django_db
    def test_create_project_creates_project_identifier(self, api_key_client, workspace):
        response = api_key_client.post(
            f"/api/v1/workspaces/{workspace.slug}/projects/",
            {"name": "Identifier Project", "identifier": "IDP"},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED, f"Got {response.status_code}: {response.data!r}"
        project = Project.objects.get(id=response.data["id"])
        identifier = ProjectIdentifier.objects.get(project=project)
        assert identifier.name == project.identifier == "IDP"
        assert identifier.workspace_id == workspace.id
