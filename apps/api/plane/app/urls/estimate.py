# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path


from plane.app.views import (
    ProjectEstimatePointEndpoint,
    BulkEstimatePointEndpoint,
    EstimatePointEndpoint,
    IssueEstimateRollupEndpoint,
    IssueEstimateValueEndpoint,
    IssueSpendValueEndpoint,
    ProjectEstimateValuesEndpoint,
    ProjectSpendValuesEndpoint,
    ProjectModuleReportEndpoint,
    ProjectEstimateAccuracyEndpoint,
)


urlpatterns = [
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/estimate-rollup/",
        IssueEstimateRollupEndpoint.as_view(),
        name="issue-estimate-rollup",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/spend-values/",
        IssueSpendValueEndpoint.as_view(),
        name="issue-spend-values",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/spend-values/<uuid:estimate_id>/",
        IssueSpendValueEndpoint.as_view(),
        name="issue-spend-value",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/estimate-values/",
        IssueEstimateValueEndpoint.as_view(),
        name="issue-estimate-values",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/estimate-values/<uuid:estimate_id>/",
        IssueEstimateValueEndpoint.as_view(),
        name="issue-estimate-value",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/project-estimates/",
        ProjectEstimatePointEndpoint.as_view(),
        name="project-estimate-points",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/estimate-values/",
        ProjectEstimateValuesEndpoint.as_view(),
        name="project-estimate-values",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/spend-values/",
        ProjectSpendValuesEndpoint.as_view(),
        name="project-spend-values",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/module-report/",
        ProjectModuleReportEndpoint.as_view(),
        name="project-module-report",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/estimate-accuracy/",
        ProjectEstimateAccuracyEndpoint.as_view(),
        name="project-estimate-accuracy",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/estimates/",
        BulkEstimatePointEndpoint.as_view({"get": "list", "post": "create"}),
        name="bulk-create-estimate-points",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/estimates/<uuid:estimate_id>/",
        BulkEstimatePointEndpoint.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="bulk-create-estimate-points",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/estimates/<uuid:estimate_id>/estimate-points/",
        EstimatePointEndpoint.as_view({"post": "create"}),
        name="estimate-points",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/estimates/<uuid:estimate_id>/estimate-points/<estimate_point_id>/",
        EstimatePointEndpoint.as_view({"patch": "partial_update", "delete": "destroy"}),
        name="estimate-points",
    ),
]
