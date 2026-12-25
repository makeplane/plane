# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path


from plane.app.views import UnsplashEndpoint
from plane.app.views import GPTIntegrationEndpoint, WorkspaceGPTIntegrationEndpoint
from plane.app.views.ai_quota import WorkspaceAIQuotaEndpoint, WorkspaceAIUsageEndpoint


urlpatterns = [
    path("workspaces/<str:slug>/ai-usage/", WorkspaceAIUsageEndpoint.as_view(), name="workspace-ai-usage"),
    path("workspaces/<str:slug>/ai-quotas/", WorkspaceAIQuotaEndpoint.as_view(), name="workspace-ai-quotas"),
    path("unsplash/", UnsplashEndpoint.as_view(), name="unsplash"),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/ai-assistant/",
        GPTIntegrationEndpoint.as_view(),
        name="importer",
    ),
    path(
        "workspaces/<str:slug>/ai-assistant/",
        WorkspaceGPTIntegrationEndpoint.as_view(),
        name="importer",
    ),
]
