# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import re

# Django imports
from django.db.models import Case, IntegerField, Q, Value, When

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, WorkspaceUserPermission
from plane.billing.services.entitlements import (
    CHAT_FLAG_CODE,
    editor_references_rejection,
    feature_gate_rejection,
)
from plane.db.models import Issue, Label, Module, Workspace

from ..base import BaseAPIView

RESULT_LIMIT = 5
# "TEST-12": a work item named by its identifier
WORK_ITEM_KEY = re.compile(r"^(\w+)-(\d{1,9})$")


class EditorReferenceSearchEndpoint(BaseAPIView):
    """What `!` (work items and modules) and `#` (labels) offer in a comment.

    Searches every project of the workspace that the user is an active member of,
    listing the project being written in first.
    """

    permission_classes = (WorkspaceUserPermission,)

    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        # chat is gated by its own flag, so references work there without the comment feature
        if request.query_params.get("context") == "chat":
            rejection = feature_gate_rejection(workspace, CHAT_FLAG_CODE)
        else:
            rejection = editor_references_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        kind = request.query_params.get("type", "item")
        query = request.query_params.get("query", "").strip()
        current = self._current_project(request)
        only = current if request.query_params.get("project_only") == "true" else None

        if kind == "label":
            return Response({"labels": self._labels(slug, query, current)}, status=status.HTTP_200_OK)
        if kind == "item":
            return Response(
                {
                    "work_items": self._work_items(slug, query, current, only),
                    "modules": self._modules(slug, query, current, only),
                },
                status=status.HTTP_200_OK,
            )
        return Response({"error": "type must be item or label"}, status=status.HTTP_400_BAD_REQUEST)

    def _current_project(self, request):
        value = request.query_params.get("project_id", "")
        return value if re.fullmatch(r"[0-9a-fA-F-]{36}", value) else None

    def _membership(self):
        return {
            "project__project_projectmember__member": self.request.user,
            "project__project_projectmember__is_active": True,
            "project__project_projectmember__deleted_at__isnull": True,
            "project__archived_at__isnull": True,
        }

    def _ordered(self, queryset, current, fields):
        first = Case(
            When(project_id=current, then=Value(0)),
            default=Value(1),
            output_field=IntegerField(),
        )
        return list(
            queryset.annotate(is_elsewhere=first)
            .order_by("is_elsewhere", "-created_at")
            .values(*fields, "is_elsewhere", "created_at")
            .distinct()[:RESULT_LIMIT]
        )

    def _work_items(self, slug, query, current, only):
        match = Q()
        if query:
            match = Q(name__icontains=query)
            key = WORK_ITEM_KEY.match(query)
            if key:
                match |= Q(project__identifier__iexact=key.group(1), sequence_id=int(key.group(2)))
            elif query.isdigit() and len(query) < 10:
                match |= Q(sequence_id=int(query))
        issues = Issue.issue_objects.filter(
            match,
            Q(project__project_projectmember__role__gt=ROLE.GUEST.value)
            | Q(project__guest_view_all_features=True)
            | Q(created_by=self.request.user),
            workspace__slug=slug,
            **self._membership(),
        )
        if only:
            issues = issues.filter(project_id=only)
        return self._ordered(issues, current, ["id", "name", "sequence_id", "project_id", "project__identifier"])

    def _modules(self, slug, query, current, only):
        modules = Module.objects.filter(
            Q(name__icontains=query) if query else Q(),
            workspace__slug=slug,
            archived_at__isnull=True,
            **self._membership(),
        )
        if only:
            modules = modules.filter(project_id=only)
        return self._ordered(modules, current, ["id", "name", "project_id", "project__identifier"])

    def _labels(self, slug, query, current):
        labels = Label.objects.filter(
            Q(name__icontains=query) if query else Q(),
            workspace__slug=slug,
            **self._membership(),
        )
        return self._ordered(labels, current, ["id", "name", "color", "project_id", "project__identifier"])
