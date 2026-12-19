# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Project Mindmap endpoints. Tree rules live in plane.utils.mindmap; these views only route,
gate (plan + role), scope every lookup to the URL's workspace/project/map, and shape responses."""

# Python imports
from collections.abc import Mapping

# Django imports
from django.db import transaction
from django.http import Http404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ProjectEntityPermission
from plane.app.views.base import BaseAPIView
from plane.billing.services.entitlements import project_mindmap_rejection
from plane.db.models import MindMap, MindMapLink, MindMapNode, Project
from plane.utils.mindmap import (
    UNSET,
    MindMapRuleError,
    create_link,
    create_node,
    delete_node,
    fill_from_modules,
    serialize_mindmap,
    update_node,
)


def _name_from(request):
    name = request.data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise MindMapRuleError("A name is required.")
    return name.strip()[:255]


def _serialize_link(link):
    return {"id": link.id, "source_id": link.source_id, "target_id": link.target_id, "label": link.label}


class MindMapBaseEndpoint(BaseAPIView):
    """Common gate: plan flag first, then rule errors become HTTP 400."""

    permission_classes = [ProjectEntityPermission]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method in ("POST", "PUT", "PATCH") and not isinstance(request.data, Mapping):
            raise MindMapRuleError("The request body must be an object.")
        self.project = (
            Project.objects.select_related("workspace")
            .filter(pk=self.project_id, workspace__slug=self.workspace_slug)
            .first()
        )
        if self.project is None:
            raise Http404

    def handle_exception(self, exc):
        if isinstance(exc, MindMapRuleError):
            return Response({"error": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)

    def rejection(self):
        rejection = project_mindmap_rejection(self.project.workspace)
        if rejection is None:
            return None
        return Response(rejection, status=status.HTTP_403_FORBIDDEN)

    def get_mindmap(self, mindmap_id, lock=False):
        queryset = MindMap.objects.filter(
            pk=mindmap_id, project_id=self.project.pk, workspace__slug=self.workspace_slug
        )
        if lock:
            # of=("self",): the workspace__slug filter joins workspaces; lock the map row only.
            queryset = queryset.select_for_update(of=("self",))
        mindmap = queryset.first()
        if mindmap is None:
            raise Http404
        return mindmap

    def get_node(self, mindmap, node_id):
        node = MindMapNode.objects.filter(pk=node_id, mindmap=mindmap).select_related("mindmap").first()
        if node is None:
            raise Http404
        return node

    @staticmethod
    def node_payload(mindmap, node_id):
        return next(row for row in serialize_mindmap(mindmap)["nodes"] if row["id"] == node_id)


class MindMapListEndpoint(MindMapBaseEndpoint):
    def get(self, request, slug, project_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        maps = MindMap.objects.filter(project_id=self.project.pk, workspace__slug=slug)
        return Response([{"id": m.id, "name": m.name} for m in maps], status=status.HTTP_200_OK)

    def post(self, request, slug, project_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        mindmap = MindMap.objects.create(
            name=_name_from(request), project_id=self.project.pk, workspace_id=self.project.workspace_id
        )
        return Response(serialize_mindmap(mindmap), status=status.HTTP_201_CREATED)


class MindMapDetailEndpoint(MindMapBaseEndpoint):
    def get(self, request, slug, project_id, mindmap_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        return Response(serialize_mindmap(self.get_mindmap(mindmap_id)), status=status.HTTP_200_OK)

    def patch(self, request, slug, project_id, mindmap_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        mindmap = self.get_mindmap(mindmap_id)
        mindmap.name = _name_from(request)
        mindmap.save(update_fields=["name", "updated_at"])
        return Response(serialize_mindmap(mindmap), status=status.HTTP_200_OK)

    def delete(self, request, slug, project_id, mindmap_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        self.get_mindmap(mindmap_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MindMapNodeListEndpoint(MindMapBaseEndpoint):
    def post(self, request, slug, project_id, mindmap_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        # Lock the map row so two concurrent creates cannot both see "no root" and add two roots.
        with transaction.atomic():
            mindmap = self.get_mindmap(mindmap_id, lock=True)
            text = request.data.get("text", "")
            if not isinstance(text, str):
                raise MindMapRuleError("The text must be a string.")
            node = create_node(
                mindmap,
                parent_id=request.data.get("parent_id"),
                text=text,
                module_id=request.data.get("module_id"),
            )
        return Response(self.node_payload(mindmap, node.id), status=status.HTTP_201_CREATED)


class MindMapNodeDetailEndpoint(MindMapBaseEndpoint):
    def patch(self, request, slug, project_id, mindmap_id, node_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        data = request.data
        text = data.get("text")
        if text is not None and not isinstance(text, str):
            raise MindMapRuleError("The text must be a string.")
        # Lock the map, then read the node and run every tree rule against the locked state, so two
        # concurrent moves cannot both pass the cycle check and a parent cannot be deleted under a move.
        with transaction.atomic():
            mindmap = self.get_mindmap(mindmap_id, lock=True)
            node = self.get_node(mindmap, node_id)
            update_node(
                node,
                text=text,
                parent_id=data["parent_id"] if "parent_id" in data else UNSET,
                position=data.get("position"),
                module_id=data["module_id"] if "module_id" in data else UNSET,
            )
        return Response(self.node_payload(mindmap, node.id), status=status.HTTP_200_OK)

    def delete(self, request, slug, project_id, mindmap_id, node_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        with transaction.atomic():
            mindmap = self.get_mindmap(mindmap_id, lock=True)
            delete_node(self.get_node(mindmap, node_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class MindMapLinkListEndpoint(MindMapBaseEndpoint):
    def post(self, request, slug, project_id, mindmap_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        label = request.data.get("label", "")
        if not isinstance(label, str):
            raise MindMapRuleError("The label must be a string.")
        # Lock the map so two opposite-direction POSTs cannot both pass the undirected duplicate check.
        with transaction.atomic():
            mindmap = self.get_mindmap(mindmap_id, lock=True)
            link = create_link(
                mindmap,
                source_id=request.data.get("source_id"),
                target_id=request.data.get("target_id"),
                label=label[:255],
            )
        return Response(_serialize_link(link), status=status.HTTP_201_CREATED)


class MindMapLinkDetailEndpoint(MindMapBaseEndpoint):
    def get_link(self, mindmap_id, link_id):
        mindmap = self.get_mindmap(mindmap_id)
        link = MindMapLink.objects.filter(pk=link_id, mindmap=mindmap).first()
        if link is None:
            raise Http404
        return link

    def patch(self, request, slug, project_id, mindmap_id, link_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        link = self.get_link(mindmap_id, link_id)
        label = request.data.get("label")
        if not isinstance(label, str):
            raise MindMapRuleError("The label must be a string.")
        link.label = label[:255]
        link.save(update_fields=["label", "updated_at"])
        return Response(_serialize_link(link), status=status.HTTP_200_OK)

    def delete(self, request, slug, project_id, mindmap_id, link_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        self.get_link(mindmap_id, link_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MindMapFillFromModulesEndpoint(MindMapBaseEndpoint):
    def post(self, request, slug, project_id, mindmap_id):
        if (blocked := self.rejection()) is not None:
            return blocked
        with transaction.atomic():
            mindmap = self.get_mindmap(mindmap_id, lock=True)
            added = fill_from_modules(mindmap)
        return Response({"added": added, "mindmap": serialize_mindmap(mindmap)}, status=status.HTTP_200_OK)
