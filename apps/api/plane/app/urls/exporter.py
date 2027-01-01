# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.app.views import ExportIssuesEndpoint, WorkRecapExportEndpoint, WorkRecapPreviewEndpoint


urlpatterns = [
    path(
        "workspaces/<str:slug>/export-issues/",
        ExportIssuesEndpoint.as_view(),
        name="export-issues",
    ),
    path(
        "workspaces/<str:slug>/work-recap/preview/",
        WorkRecapPreviewEndpoint.as_view(),
        name="work-recap-preview",
    ),
    path(
        "workspaces/<str:slug>/work-recap/export/",
        WorkRecapExportEndpoint.as_view(),
        name="work-recap-export",
    ),
]
