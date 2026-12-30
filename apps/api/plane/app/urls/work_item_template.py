# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.app.views import (
    ApplyWorkItemTemplateEndpoint,
    ProductTemplateTaskListEndpoint,
    WorkItemTemplateDetailEndpoint,
    WorkItemTemplateListEndpoint,
)

urlpatterns = [
    path(
        "workspaces/<str:slug>/work-item-templates/",
        WorkItemTemplateListEndpoint.as_view(),
        name="work-item-templates",
    ),
    path(
        "workspaces/<str:slug>/work-item-templates/<uuid:pk>/",
        WorkItemTemplateDetailEndpoint.as_view(),
        name="work-item-template-detail",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/apply-template/",
        ApplyWorkItemTemplateEndpoint.as_view(),
        name="apply-work-item-template",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/template-tasks/",
        ProductTemplateTaskListEndpoint.as_view(),
        name="product-template-tasks",
    ),
]
