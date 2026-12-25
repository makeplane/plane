# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path


from plane.app.views import UnsplashEndpoint
from plane.app.views import GPTIntegrationEndpoint, WorkspaceGPTIntegrationEndpoint
from plane.app.views.ai_models import WorkspaceAIModelAccessEndpoint, WorkspaceAIModelsEndpoint
from plane.app.views.ai_quota import (
    WorkspaceAIPackBuyEndpoint,
    WorkspaceAIPurchaseEndpoint,
    WorkspaceAIQuotaEndpoint,
    WorkspaceAIUsageEndpoint,
)


urlpatterns = [
    path("workspaces/<str:slug>/ai-packs/<uuid:pk>/buy/", WorkspaceAIPackBuyEndpoint.as_view(), name="ai-pack-buy"),
    path("workspaces/<str:slug>/ai-purchases/<uuid:pk>/", WorkspaceAIPurchaseEndpoint.as_view(), name="ai-purchase"),
    path("workspaces/<str:slug>/ai-usage/", WorkspaceAIUsageEndpoint.as_view(), name="workspace-ai-usage"),
    path("workspaces/<str:slug>/ai-quotas/", WorkspaceAIQuotaEndpoint.as_view(), name="workspace-ai-quotas"),
    path("workspaces/<str:slug>/ai-models/", WorkspaceAIModelsEndpoint.as_view(), name="workspace-ai-models"),
    path(
        "workspaces/<str:slug>/ai-model-access/",
        WorkspaceAIModelAccessEndpoint.as_view(),
        name="workspace-ai-model-access",
    ),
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
