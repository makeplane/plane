# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.app.views import (
    MindMapListEndpoint,
    MindMapDetailEndpoint,
    MindMapNodeListEndpoint,
    MindMapNodeDetailEndpoint,
    MindMapLinkListEndpoint,
    MindMapLinkDetailEndpoint,
    MindMapFillFromModulesEndpoint,
)

_BASE = "workspaces/<str:slug>/projects/<uuid:project_id>/mindmaps/"

urlpatterns = [
    path(_BASE, MindMapListEndpoint.as_view(), name="project-mindmaps"),
    path(_BASE + "<uuid:mindmap_id>/", MindMapDetailEndpoint.as_view(), name="project-mindmap-detail"),
    path(_BASE + "<uuid:mindmap_id>/nodes/", MindMapNodeListEndpoint.as_view(), name="project-mindmap-nodes"),
    path(
        _BASE + "<uuid:mindmap_id>/nodes/<uuid:node_id>/",
        MindMapNodeDetailEndpoint.as_view(),
        name="project-mindmap-node-detail",
    ),
    path(_BASE + "<uuid:mindmap_id>/links/", MindMapLinkListEndpoint.as_view(), name="project-mindmap-links"),
    path(
        _BASE + "<uuid:mindmap_id>/links/<uuid:link_id>/",
        MindMapLinkDetailEndpoint.as_view(),
        name="project-mindmap-link-detail",
    ),
    path(
        _BASE + "<uuid:mindmap_id>/fill-from-modules/",
        MindMapFillFromModulesEndpoint.as_view(),
        name="project-mindmap-fill-from-modules",
    ),
]
