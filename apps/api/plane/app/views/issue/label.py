# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import random

# Django imports
from django.db import IntegrityError, transaction
from django.db.models import Q

# Third Party imports
from rest_framework.response import Response
from rest_framework import status

# Module imports
from .. import BaseViewSet, BaseAPIView
from plane.app.serializers import LabelSerializer
from plane.app.permissions import allow_permission, ProjectBasePermission, ROLE
from plane.db.models import IssueView, Project, Label
from plane.utils.cache import invalidate_cache
from plane.utils.filters.cleanup import remove_values_from_rich_filters


class LabelViewSet(BaseViewSet):
    serializer_class = LabelSerializer
    model = Label
    permission_classes = [ProjectBasePermission]

    def get_queryset(self):
        return self.filter_queryset(
            super()
            .get_queryset()
            .filter(workspace__slug=self.kwargs.get("slug"))
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
            )
            .select_related("project")
            .select_related("workspace")
            .select_related("parent")
            .distinct()
            .order_by("sort_order")
        )

    @allow_permission([ROLE.ADMIN])
    @invalidate_cache(path="/api/workspaces/:slug/labels/", url_params=True, user=False, multiple=True)
    def create(self, request, slug, project_id):
        try:
            serializer = LabelSerializer(data=request.data, context={"project_id": project_id})
            if serializer.is_valid():
                serializer.save(project_id=project_id)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except IntegrityError:
            return Response(
                {"error": "Label with the same name already exists in the project"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @allow_permission([ROLE.ADMIN])
    @invalidate_cache(path="/api/workspaces/:slug/labels/", url_params=True, user=False)
    def partial_update(self, request, *args, **kwargs):
        # Check if the label name is unique within the project
        if (
            "name" in request.data
            and Label.objects.filter(project_id=kwargs["project_id"], name=request.data["name"])
            .exclude(pk=kwargs["pk"])
            .exists()
        ):
            return Response(
                {"error": "Label with the same name already exists in the project"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = LabelSerializer(
            instance=self.get_object(),
            data=request.data,
            context={"project_id": kwargs["project_id"]},
            partial=True,
        )

        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @allow_permission([ROLE.ADMIN])
    @invalidate_cache(path="/api/workspaces/:slug/labels/", url_params=True, user=False)
    def destroy(self, request, *args, **kwargs):
        label = self.get_object()
        with transaction.atomic():
            remove_label_from_saved_views(label)
            return super().destroy(request, *args, **kwargs)


def remove_label_from_saved_views(label):
    """
    Drop a deleted label from the filters of the saved views that use it, so a
    view does not keep filtering on a label id that no longer exists.
    """
    label_id = str(label.id)
    views = IssueView.objects.filter(
        Q(rich_filters__icontains=label_id) | Q(filters__icontains=label_id),
        workspace_id=label.workspace_id,
    )
    for view in views:
        update_fields = []

        rich_filters, changed = remove_values_from_rich_filters(view.rich_filters, "label_id", [label_id])
        if changed:
            view.rich_filters = rich_filters
            update_fields.append("rich_filters")

        labels = view.filters.get("labels") if isinstance(view.filters, dict) else None
        if isinstance(labels, list) and label_id in [str(value) for value in labels]:
            view.filters = {**view.filters, "labels": [value for value in labels if str(value) != label_id] or None}
            update_fields += ["filters", "query"]

        if update_fields:
            view.save(update_fields=update_fields + ["updated_at"])


class BulkCreateIssueLabelsEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        label_data = request.data.get("label_data", [])

        project = Project.objects.get(pk=project_id)

        labels = Label.objects.bulk_create(
            [
                Label(
                    name=label.get("name", "Migrated"),
                    description=label.get("description", "Migrated Issue"),
                    color=f"#{random.randint(0, 0xFFFFFF + 1):06X}",
                    project_id=project_id,
                    workspace_id=project.workspace_id,
                    created_by=request.user,
                    updated_by=request.user,
                )
                for label in label_data
            ],
            batch_size=50,
            ignore_conflicts=True,
        )

        return Response(
            {"labels": LabelSerializer(labels, many=True).data},
            status=status.HTTP_201_CREATED,
        )
