# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The AI assistant routes share one per-user request limit."""

from unittest.mock import patch

import pytest
from django.core.cache import cache
from rest_framework import status

from plane.db.models import Project, ProjectMember
from plane.throttles.ai import AIAssistantRateThrottle

MODULE = "plane.app.views.external.base"


@pytest.mark.contract
@pytest.mark.django_db
@patch(f"{MODULE}.get_llm_response", return_value=("ok", None))
@patch(f"{MODULE}.get_llm_config", return_value=("key", "gpt-4o-mini", "openai"))
def test_ai_assistant_requests_are_limited_per_user(
    _config, llm_response, session_client, workspace, create_user, monkeypatch
):
    monkeypatch.setattr(AIAssistantRateThrottle, "rate", "2/minute", raising=False)
    cache.clear()
    project = Project.objects.create(name="AI", identifier="AI", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    workspace_url = f"/api/workspaces/{workspace.slug}/ai-assistant/"
    project_url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/ai-assistant/"

    codes = [
        session_client.post(url, {"task": "t", "prompt": "p"}, format="json").status_code
        for url in (workspace_url, project_url, workspace_url, project_url)
    ]

    assert codes == [status.HTTP_200_OK] * 2 + [status.HTTP_429_TOO_MANY_REQUESTS] * 2
    assert llm_response.call_count == 2
    cache.clear()
