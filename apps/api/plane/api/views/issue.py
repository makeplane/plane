# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json
import uuid
import re

# Django imports
from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpResponseRedirect
from django.db import IntegrityError, transaction
from django.db.models import (
    Case,
    CharField,
    Count,
    Exists,
    F,
    FilteredRelation,
    Func,
    Max,
    OuterRef,
    Q,
    Value,
    When,
    Subquery,
)

from django.utils import timezone
from django.conf import settings

# Third party imports
from rest_framework import status
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

# drf-spectacular imports
from drf_spectacular.utils import (
    extend_schema,
    OpenApiParameter,
    OpenApiResponse,
    OpenApiExample,
    OpenApiRequest,
)
from drf_spectacular.types import OpenApiTypes

# Module imports
from plane.api.serializers import (
    IssueAttachmentSerializer,
    IssueActivitySerializer,
    IssueCommentSerializer,
    IssueLinkSerializer,
    IssueRelationCreateSerializer,
    IssueRelationResponseSerializer,
    IssueRelationSerializer,
    IssueSerializer,
    LabelSerializer,
    IssueAttachmentUploadSerializer,
    IssueSearchSerializer,
    IssueCommentCreateSerializer,
    IssueLinkCreateSerializer,
    IssueLinkUpdateSerializer,
    LabelCreateUpdateSerializer,
    RelatedIssueSerializer,
    WorkItemDependencyCreateSerializer,
)
from plane.app.permissions import (
    ProjectAdminPermission,
    ProjectEntityPermission,
    ProjectLitePermission,
    ProjectMemberPermission,
    WorkspaceUserPermission,
)
from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import (
    Issue,
    IssueActivity,
    FileAsset,
    IssueComment,
    IssueLink,
    IssueRelation,
    Label,
    Project,
    ProjectMember,
    CycleIssue,
    Workspace,
    WorkspaceMember,
)
from plane.settings.storage import S3Storage
from plane.utils.path_validator import sanitize_filename
from plane.utils.order_queryset import (
    ACTIVITY_ORDER_BY_ALLOWLIST,
    ISSUE_GROUP_BY_ALLOWLIST,
    ISSUE_ORDER_BY_ALLOWLIST,
    sanitize_order_by,
)
from plane.bgtasks.storage_metadata_task import get_asset_object_metadata
from .base import BaseAPIView
from plane.utils.host import base_host
from plane.utils.pql import apply_pql
from plane.utils.serializers import writable_data
from plane.utils.issue_relation_mapper import get_actual_relation, get_inverse_relation
from plane.app.views.issue.relation import (
    PUBLIC_RELATION_FIELDS,
    build_related_work_items_queryset,
    group_issue_relations,
)
from plane.bgtasks.webhook_task import model_activity
from plane.app.permissions import ROLE
from plane.utils.openapi import (
    work_item_docs,
    work_item_relation_docs,
    label_docs,
    issue_link_docs,
    issue_comment_docs,
    issue_activity_docs,
    issue_attachment_docs,
    WORKSPACE_SLUG_PARAMETER,
    PROJECT_IDENTIFIER_PARAMETER,
    ISSUE_IDENTIFIER_PARAMETER,
    PROJECT_ID_PARAMETER,
    ISSUE_ID_PARAMETER,
    LABEL_ID_PARAMETER,
    COMMENT_ID_PARAMETER,
    LINK_ID_PARAMETER,
    ATTACHMENT_ID_PARAMETER,
    ACTIVITY_ID_PARAMETER,
    PROJECT_ID_QUERY_PARAMETER,
    CURSOR_PARAMETER,
    PER_PAGE_PARAMETER,
    EXTERNAL_ID_PARAMETER,
    EXTERNAL_SOURCE_PARAMETER,
    ORDER_BY_PARAMETER,
    SEARCH_PARAMETER_REQUIRED,
    LIMIT_PARAMETER,
    WORKSPACE_SEARCH_PARAMETER,
    FIELDS_PARAMETER,
    EXPAND_PARAMETER,
    PQL_PARAMETER,
    create_paginated_response,
    # Request Examples
    ISSUE_CREATE_EXAMPLE,
    ISSUE_UPDATE_EXAMPLE,
    ISSUE_UPSERT_EXAMPLE,
    LABEL_CREATE_EXAMPLE,
    LABEL_UPDATE_EXAMPLE,
    ISSUE_LINK_CREATE_EXAMPLE,
    ISSUE_LINK_UPDATE_EXAMPLE,
    ISSUE_COMMENT_CREATE_EXAMPLE,
    ISSUE_COMMENT_UPDATE_EXAMPLE,
    ISSUE_ATTACHMENT_UPLOAD_EXAMPLE,
    ATTACHMENT_UPLOAD_CONFIRM_EXAMPLE,
    # Response Examples
    ISSUE_EXAMPLE,
    LABEL_EXAMPLE,
    ISSUE_LINK_EXAMPLE,
    ISSUE_COMMENT_EXAMPLE,
    ISSUE_ATTACHMENT_EXAMPLE,
    ISSUE_ATTACHMENT_NOT_UPLOADED_EXAMPLE,
    ISSUE_SEARCH_EXAMPLE,
    WORK_ITEM_NOT_FOUND_RESPONSE,
    ISSUE_NOT_FOUND_RESPONSE,
    PROJECT_NOT_FOUND_RESPONSE,
    EXTERNAL_ID_EXISTS_RESPONSE,
    DELETED_RESPONSE,
    ARCHIVED_RESPONSE,
    UNARCHIVED_RESPONSE,
    CANNOT_ARCHIVE_RESPONSE,
    ADMIN_ONLY_RESPONSE,
    LABEL_NOT_FOUND_RESPONSE,
    LABEL_NAME_EXISTS_RESPONSE,
    INVALID_REQUEST_RESPONSE,
    LINK_NOT_FOUND_RESPONSE,
    COMMENT_NOT_FOUND_RESPONSE,
    ATTACHMENT_NOT_FOUND_RESPONSE,
    BAD_SEARCH_REQUEST_RESPONSE,
    UNAUTHORIZED_RESPONSE,
    FORBIDDEN_RESPONSE,
    WORKSPACE_NOT_FOUND_RESPONSE,
)
from plane.bgtasks.work_item_link_task import crawl_work_item_link_title


def user_has_issue_permission(user_id, project_id, allowed_roles=None):
    # No creator shortcut: a work item's creator loses access once removed from the project.
    qs = ProjectMember.objects.filter(
        project_id=project_id,
        member_id=user_id,
        is_active=True,
    )
    if allowed_roles is not None:
        qs = qs.filter(role__in=allowed_roles)

    return qs.exists()


def is_active_project_member(user_id, project_id):
    return ProjectMember.objects.filter(project_id=project_id, member_id=user_id, is_active=True).exists()


def is_project_or_workspace_admin(user_id, project_id, slug):
    """An active project admin, or a workspace admin who is an active project
    member (the admin rule of the app's `allow_permission`)."""
    project_member = ProjectMember.objects.filter(
        workspace__slug=slug, project_id=project_id, member_id=user_id, is_active=True
    ).first()
    return project_member is not None and (
        project_member.role == ROLE.ADMIN.value
        or WorkspaceMember.objects.filter(
            workspace__slug=slug, member_id=user_id, role=ROLE.ADMIN.value, is_active=True
        ).exists()
    )


def is_restricted_guest(user_id, project_id, slug):
    """A "restricted guest" holds the GUEST role on a project that has not
    enabled `guest_view_all_features`, and may only see work items they
    created (mirrors `IssueViewSet.list`/`.retrieve` in app/views/issue)."""
    return ProjectMember.objects.filter(
        workspace__slug=slug,
        project_id=project_id,
        member_id=user_id,
        is_active=True,
        role=ROLE.GUEST.value,
        project__guest_view_all_features=False,
    ).exists()


def guest_cannot_view_issue(user_id, issue, slug):
    """True when `issue` exists but a restricted guest did not create it.
    Callers deny the whole request with 404, the same response as a missing
    issue."""
    return issue is not None and issue.created_by_id != user_id and is_restricted_guest(user_id, issue.project_id, slug)


def visible_issue_q(user):
    """Issue filter for work items `user` may view, across projects: every
    issue in a project where they are an active member above GUEST or a GUEST
    with `guest_view_all_features`, otherwise only the issues they created."""
    return (
        Q(
            project__project_projectmember__member=user,
            project__project_projectmember__is_active=True,
            project__project_projectmember__role__gt=ROLE.GUEST.value,
        )
        | Q(
            project__project_projectmember__member=user,
            project__project_projectmember__is_active=True,
            project__project_projectmember__role=ROLE.GUEST.value,
            project__guest_view_all_features=True,
        )
        | Q(
            project__project_projectmember__member=user,
            project__project_projectmember__is_active=True,
            project__project_projectmember__role=ROLE.GUEST.value,
            project__guest_view_all_features=False,
            created_by=user,
        )
    )


class WorkspaceIssueAPIEndpoint(BaseAPIView):
    """
    This viewset provides `retrieveByIssueId` on workspace level

    """

    model = Issue
    webhook_event = "issue"
    permission_classes = [ProjectEntityPermission]
    serializer_class = IssueSerializer
    use_read_replica = True

    @property
    def project_identifier(self):
        return self.kwargs.get("project_identifier", None)

    def get_queryset(self):
        return (
            Issue.issue_objects.annotate(
                sub_issues_count=Issue.issue_objects.filter(parent=OuterRef("id"))
                .order_by()
                .annotate(count=Func(F("id"), function="Count"))
                .values("count")
            )
            .filter(workspace__slug=self.kwargs.get("slug"))
            .filter(project__identifier=self.kwargs.get("project_identifier"))
            .select_related("project")
            .select_related("workspace")
            .select_related("state")
            .select_related("parent")
            .prefetch_related("assignees")
            .prefetch_related("labels")
            .order_by(self.kwargs.get("order_by", "-created_at"))
        ).distinct()

    @extend_schema(
        operation_id="get_workspace_work_item",
        summary="Retrieve work item by identifiers",
        description="Retrieve a specific work item using workspace slug, project identifier, and issue identifier.",
        tags=["Work Items"],
        parameters=[
            WORKSPACE_SLUG_PARAMETER,
            PROJECT_IDENTIFIER_PARAMETER,
            ISSUE_IDENTIFIER_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(
                description="Work item details",
                response=IssueSerializer,
                examples=[ISSUE_EXAMPLE],
            ),
            404: WORK_ITEM_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_identifier=None, issue_identifier=None):
        """Retrieve work item by identifiers

        Retrieve a specific work item using workspace slug, project identifier, and issue identifier.
        This endpoint provides workspace-level access to work items.
        """
        if issue_identifier and project_identifier:
            # The `<project_identifier>-<issue_identifier>` route also matches UUIDs;
            # sequence_id is an integer, so anything else can't be a work item here.
            if not issue_identifier.isdecimal():
                return Response({"error": "Work item not found"}, status=status.HTTP_404_NOT_FOUND)
            issue = Issue.issue_objects.annotate(
                sub_issues_count=Issue.issue_objects.filter(parent=OuterRef("id"))
                .order_by()
                .annotate(count=Func(F("id"), function="Count"))
                .values("count")
            ).get(
                workspace__slug=slug,
                project__identifier=project_identifier,
                sequence_id=issue_identifier,
            )
            if guest_cannot_view_issue(request.user.id, issue, slug):
                raise Issue.DoesNotExist()
            return Response(
                IssueSerializer(issue, fields=self.fields, expand=self.expand, context={"request": self.request}).data,
                status=status.HTTP_200_OK,
            )


def _unsupported_filter_response(unsupported_filters):
    return Response(
        {
            "pql": (
                "Structured filters are not supported on this Plane edition. "
                "Remove the filters parameter and use the pql parameter instead."
            ),
            "unsupported_parameters": unsupported_filters,
        },
        status=status.HTTP_400_BAD_REQUEST,
    )


def _apply_public_issue_ordering(issue_queryset, order_by_param):
    priority_order = ["urgent", "high", "medium", "low", "none"]
    state_order = ["backlog", "unstarted", "started", "completed", "cancelled"]

    if order_by_param == "priority" or order_by_param == "-priority":
        priority_order = priority_order if order_by_param == "priority" else priority_order[::-1]
        return issue_queryset.annotate(
            priority_order=Case(
                *[When(priority=p, then=Value(i)) for i, p in enumerate(priority_order)],
                output_field=CharField(),
            )
        ).order_by("priority_order")

    if order_by_param in [
        "state__name",
        "state__group",
        "-state__name",
        "-state__group",
    ]:
        state_order = state_order if order_by_param in ["state__name", "state__group"] else state_order[::-1]
        return issue_queryset.annotate(
            state_order=Case(
                *[When(state__group=state_group, then=Value(i)) for i, state_group in enumerate(state_order)],
                default=Value(len(state_order)),
                output_field=CharField(),
            )
        ).order_by("state_order")

    if order_by_param in [
        "labels__name",
        "-labels__name",
        "assignees__first_name",
        "-assignees__first_name",
    ]:
        return issue_queryset.annotate(
            max_values=Max(order_by_param[1::] if order_by_param.startswith("-") else order_by_param)
        ).order_by("-max_values" if order_by_param.startswith("-") else "max_values")

    return issue_queryset.order_by(order_by_param)


class IssueListCreateAPIEndpoint(BaseAPIView):
    """
    This viewset provides `list` and `create` on issue level
    """

    model = Issue
    webhook_event = "issue"
    permission_classes = [ProjectEntityPermission]
    serializer_class = IssueSerializer
    use_read_replica = True

    def get_queryset(self):
        return (
            Issue.issue_objects.annotate(
                sub_issues_count=Issue.issue_objects.filter(parent=OuterRef("id"))
                .order_by()
                .annotate(count=Func(F("id"), function="Count"))
                .values("count")
            )
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(workspace__slug=self.kwargs.get("slug"))
            .select_related("project")
            .select_related("workspace")
            .select_related("state")
            .select_related("parent")
            .prefetch_related("assignees")
            .prefetch_related("labels")
            .order_by(self.kwargs.get("order_by", "-created_at"))
        ).distinct()

    @work_item_docs(
        operation_id="list_work_items",
        summary="List work items",
        description="Retrieve a paginated list of all work items in a project. Supports filtering, ordering, and field selection through query parameters.",  # noqa: E501
        parameters=[
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
            EXTERNAL_ID_PARAMETER,
            EXTERNAL_SOURCE_PARAMETER,
            ORDER_BY_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
            PQL_PARAMETER,
        ],
        responses={
            200: create_paginated_response(
                IssueSerializer,
                "PaginatedWorkItemResponse",
                "Paginated list of work items",
                "Paginated Work Items",
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: PROJECT_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id):
        """List work items

        Retrieve a paginated list of all work items in a project.
        Supports filtering, ordering, and field selection through query parameters.
        """

        unsupported_filters = [param for param in ("filters",) if request.GET.get(param)]
        if unsupported_filters:
            return _unsupported_filter_response(unsupported_filters)

        external_id = request.GET.get("external_id")
        external_source = request.GET.get("external_source")

        if external_id and external_source:
            lookup = Issue.objects.filter(
                external_id=external_id,
                external_source=external_source,
                workspace__slug=slug,
                project_id=project_id,
            )
            lookup = apply_pql(lookup, request, slug, project_id)
            if isinstance(lookup, Response):
                return lookup
            issue = lookup.get()
            if guest_cannot_view_issue(request.user.id, issue, slug):
                raise Issue.DoesNotExist()
            return Response(
                IssueSerializer(issue, fields=self.fields, expand=self.expand, context={"request": self.request}).data,
                status=status.HTTP_200_OK,
            )

        # Restricted guests (GUEST role, guest_view_all_features disabled) may
        # only see work items they created -- mirrors IssueViewSet.list.
        restricted_guest = is_restricted_guest(request.user.id, project_id, slug)

        # Reject any field not in the allowlist before it reaches .order_by().
        # An unrecognised value is replaced with the safe default, preventing
        # ORM order_by injection via relational traversal (GHSA-p885-6jpg-cr2p).
        order_by_param = sanitize_order_by(
            request.GET.get("order_by", "-created_at"),
            ISSUE_ORDER_BY_ALLOWLIST,
            default="-created_at",
        )

        issue_queryset = (
            self.get_queryset()
            .annotate(
                cycle_id=Subquery(
                    CycleIssue.objects.filter(issue=OuterRef("id"), deleted_at__isnull=True).values("cycle_id")[:1]
                )
            )
            .annotate(
                link_count=IssueLink.objects.filter(issue=OuterRef("id"))
                .order_by()
                .annotate(count=Func(F("id"), function="Count"))
                .values("count")
            )
            .annotate(
                attachment_count=FileAsset.objects.filter(
                    issue_id=OuterRef("id"),
                    entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
                )
                .order_by()
                .annotate(count=Func(F("id"), function="Count"))
                .values("count")
            )
        )

        total_issue_queryset = Issue.issue_objects.filter(project_id=project_id, workspace__slug=slug)

        if restricted_guest:
            issue_queryset = issue_queryset.filter(created_by=request.user)
            total_issue_queryset = total_issue_queryset.filter(created_by=request.user)

        issue_queryset = apply_pql(issue_queryset, request, slug, project_id)
        if isinstance(issue_queryset, Response):
            return issue_queryset
        total_issue_queryset = apply_pql(total_issue_queryset, request, slug, project_id)
        if isinstance(total_issue_queryset, Response):
            return total_issue_queryset

        issue_queryset = _apply_public_issue_ordering(issue_queryset, order_by_param)

        return self.paginate(
            request=request,
            queryset=(issue_queryset),
            total_count_queryset=total_issue_queryset,
            on_results=lambda issues: IssueSerializer(
                issues, many=True, fields=self.fields, expand=self.expand, context={"request": self.request}
            ).data,
        )

    @work_item_docs(
        operation_id="create_work_item",
        summary="Create work item",
        description="Create a new work item in the specified project with the provided details.",
        request=OpenApiRequest(
            request=IssueSerializer,
            examples=[ISSUE_CREATE_EXAMPLE],
        ),
        responses={
            201: OpenApiResponse(
                description="Work Item created successfully",
                response=IssueSerializer,
                examples=[ISSUE_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: PROJECT_NOT_FOUND_RESPONSE,
            409: EXTERNAL_ID_EXISTS_RESPONSE,
        },
    )
    def post(self, request, slug, project_id):
        """Create work item

        Create a new work item in the specified project with the provided details.
        Supports external ID tracking for integration purposes.
        """
        project = Project.objects.get(pk=project_id)

        serializer = IssueSerializer(
            data=request.data,
            context={
                "project_id": project_id,
                "workspace_id": project.workspace_id,
                "default_assignee_id": project.default_assignee_id,
            },
        )

        if serializer.is_valid():
            if (
                request.data.get("external_id")
                and request.data.get("external_source")
                and Issue.objects.filter(
                    project_id=project_id,
                    workspace__slug=slug,
                    external_source=request.data.get("external_source"),
                    external_id=request.data.get("external_id"),
                ).exists()
            ):
                issue = Issue.objects.filter(
                    workspace__slug=slug,
                    project_id=project_id,
                    external_id=request.data.get("external_id"),
                    external_source=request.data.get("external_source"),
                ).first()
                return Response(
                    {
                        "error": "Issue with the same external id and external source already exists",
                        "id": str(issue.id),
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            serializer.save()

            # Track the issue
            issue_activity.delay(
                type="issue.activity.created",
                requested_data=json.dumps(self.request.data, cls=DjangoJSONEncoder),
                actor_id=str(request.user.id),
                issue_id=str(serializer.data.get("id", None)),
                project_id=str(project_id),
                current_instance=None,
                epoch=int(timezone.now().timestamp()),
                notification=True,
                origin=base_host(request=request, is_app=True),
            )

            # Send the model activity
            model_activity.delay(
                model_name="issue",
                model_id=str(serializer.data["id"]),
                requested_data=request.data,
                current_instance=None,
                actor_id=request.user.id,
                slug=slug,
                origin=base_host(request=request, is_app=True),
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class IssueDetailAPIEndpoint(BaseAPIView):
    """Issue Detail Endpoint"""

    model = Issue
    webhook_event = "issue"
    permission_classes = [ProjectEntityPermission]
    serializer_class = IssueSerializer
    use_read_replica = True

    def get_queryset(self):
        return (
            Issue.issue_objects.annotate(
                sub_issues_count=Issue.issue_objects.filter(parent=OuterRef("id"))
                .order_by()
                .annotate(count=Func(F("id"), function="Count"))
                .values("count")
            )
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(workspace__slug=self.kwargs.get("slug"))
            .select_related("project")
            .select_related("workspace")
            .select_related("state")
            .select_related("parent")
            .prefetch_related("assignees")
            .prefetch_related("labels")
            .order_by(self.kwargs.get("order_by", "-created_at"))
        ).distinct()

    @work_item_docs(
        operation_id="retrieve_work_item",
        summary="Retrieve work item",
        description="Retrieve details of a specific work item.",
        parameters=[
            PROJECT_ID_PARAMETER,
            EXTERNAL_ID_PARAMETER,
            EXTERNAL_SOURCE_PARAMETER,
            ORDER_BY_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(
                description="List of issues or issue details",
                response=IssueSerializer,
                examples=[ISSUE_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: WORK_ITEM_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, pk):
        """Retrieve work item

        Retrieve details of a specific work item.
        Supports filtering, ordering, and field selection through query parameters.
        """

        issue = Issue.issue_objects.annotate(
            sub_issues_count=Issue.issue_objects.filter(parent=OuterRef("id"))
            .order_by()
            .annotate(count=Func(F("id"), function="Count"))
            .values("count")
        ).get(workspace__slug=slug, project_id=project_id, pk=pk)
        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()
        return Response(
            IssueSerializer(issue, fields=self.fields, expand=self.expand, context={"request": self.request}).data,
            status=status.HTTP_200_OK,
        )

    @work_item_docs(
        operation_id="put_work_item",
        summary="Update or create work item",
        description="Update an existing work item identified by external ID and source, or create a new one if it doesn't exist. Requires external_id and external_source parameters for identification.",  # noqa: E501
        request=OpenApiRequest(
            request=IssueSerializer,
            examples=[ISSUE_UPSERT_EXAMPLE],
        ),
        responses={
            200: OpenApiResponse(
                description="Work Item updated successfully",
                response=IssueSerializer,
                examples=[ISSUE_EXAMPLE],
            ),
            201: OpenApiResponse(
                description="Work Item created successfully",
                response=IssueSerializer,
                examples=[ISSUE_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: WORK_ITEM_NOT_FOUND_RESPONSE,
        },
    )
    def put(self, request, slug, project_id):
        """Update or create work item

        Update an existing work item identified by external ID and source, or create a new one if it doesn't exist.
        Requires external_id and external_source parameters for identification.
        """
        # Get the entities required for putting the issue, external_id and
        # external_source are must to identify the issue here
        project = Project.objects.get(pk=project_id)
        external_id = request.data.get("external_id")
        external_source = request.data.get("external_source")

        # If the external_id and source are present, we need to find the exact
        # issue that needs to be updated with the provided external_id and
        # external_source
        if external_id and external_source:
            try:
                issue = Issue.objects.get(
                    project_id=project_id,
                    workspace__slug=slug,
                    external_id=external_id,
                    external_source=external_source,
                )

                # Get the current instance of the issue in order to track
                # changes and dispatch the issue activity
                current_instance = json.dumps(IssueSerializer(issue).data, cls=DjangoJSONEncoder)

                # Pass the requested data to the serializer for validation
                serializer = IssueSerializer(
                    issue,
                    data=request.data,
                    context={
                        "project_id": project_id,
                        "workspace_id": project.workspace_id,
                    },
                    partial=True,
                )
                if serializer.is_valid():
                    # If the serializer is valid, save the issue and dispatch
                    # the update issue activity worker event.
                    serializer.save()
                    # Read-only fields are ignored on save, so they are not reported as changes either.
                    accepted_data = writable_data(serializer, request.data)
                    issue_activity.delay(
                        type="issue.activity.updated",
                        requested_data=json.dumps(accepted_data, cls=DjangoJSONEncoder),
                        actor_id=str(request.user.id),
                        issue_id=str(issue.id),
                        project_id=str(project_id),
                        current_instance=current_instance,
                        epoch=int(timezone.now().timestamp()),
                        notification=True,
                        origin=base_host(request=request, is_app=True),
                    )
                    # Send the model activity for webhook dispatch
                    model_activity.delay(
                        model_name="issue",
                        model_id=str(issue.id),
                        requested_data=accepted_data,
                        current_instance=current_instance,
                        actor_id=request.user.id,
                        slug=slug,
                        origin=base_host(request=request, is_app=True),
                    )
                    return Response(serializer.data, status=status.HTTP_200_OK)
                return Response(
                    # If the serializer is not valid, respond with 400 bad
                    # request
                    serializer.errors,
                    status=status.HTTP_400_BAD_REQUEST,
                )
            except Issue.DoesNotExist:
                # If the issue does not exist, a new record needs to be created
                # for the requested data.
                # Serialize the data with the context of the project and
                # workspace
                serializer = IssueSerializer(
                    data=request.data,
                    context={
                        "project_id": project_id,
                        "workspace_id": project.workspace_id,
                        "default_assignee_id": project.default_assignee_id,
                    },
                )

                # If the serializer is valid, save the issue and dispatch the
                # issue activity worker event as created
                if serializer.is_valid():
                    serializer.save()

                    issue_activity.delay(
                        type="issue.activity.created",
                        requested_data=json.dumps(self.request.data, cls=DjangoJSONEncoder),
                        actor_id=str(request.user.id),
                        issue_id=str(serializer.data.get("id", None)),
                        project_id=str(project_id),
                        current_instance=None,
                        epoch=int(timezone.now().timestamp()),
                        notification=True,
                        origin=base_host(request=request, is_app=True),
                    )
                    # Send the model activity for webhook dispatch
                    model_activity.delay(
                        model_name="issue",
                        model_id=str(serializer.data["id"]),
                        requested_data=request.data,
                        current_instance=None,
                        actor_id=request.user.id,
                        slug=slug,
                        origin=base_host(request=request, is_app=True),
                    )
                    return Response(serializer.data, status=status.HTTP_201_CREATED)
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        else:
            return Response(
                {"error": "external_id and external_source are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @work_item_docs(
        operation_id="update_work_item",
        summary="Partially update work item",
        description="Partially update an existing work item with the provided fields. Supports external ID validation to prevent conflicts.",  # noqa: E501
        parameters=[
            PROJECT_ID_PARAMETER,
        ],
        request=OpenApiRequest(
            request=IssueSerializer,
            examples=[ISSUE_UPDATE_EXAMPLE],
        ),
        responses={
            200: OpenApiResponse(
                description="Work Item patched successfully",
                response=IssueSerializer,
                examples=[ISSUE_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: WORK_ITEM_NOT_FOUND_RESPONSE,
            409: EXTERNAL_ID_EXISTS_RESPONSE,
        },
    )
    def patch(self, request, slug, project_id, pk):
        """Update work item

        Partially update an existing work item with the provided fields.
        Supports external ID validation to prevent conflicts.
        """
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=pk)
        project = Project.objects.get(pk=project_id)
        current_instance = json.dumps(IssueSerializer(issue).data, cls=DjangoJSONEncoder)
        serializer = IssueSerializer(
            issue,
            data=request.data,
            context={"project_id": project_id, "workspace_id": project.workspace_id},
            partial=True,
        )
        if serializer.is_valid():
            if (
                request.data.get("external_id")
                and (issue.external_id != str(request.data.get("external_id")))
                and Issue.objects.filter(
                    project_id=project_id,
                    workspace__slug=slug,
                    external_source=request.data.get("external_source", issue.external_source),
                    external_id=request.data.get("external_id"),
                ).exists()
            ):
                return Response(
                    {
                        "error": "Issue with the same external id and external source already exists",
                        "id": str(issue.id),
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            serializer.save()
            # Read-only fields are ignored on save, so they are not reported as changes either.
            accepted_data = writable_data(serializer, request.data)
            issue_activity.delay(
                type="issue.activity.updated",
                requested_data=json.dumps(accepted_data, cls=DjangoJSONEncoder),
                actor_id=str(request.user.id),
                issue_id=str(pk),
                project_id=str(project_id),
                current_instance=current_instance,
                epoch=int(timezone.now().timestamp()),
                notification=True,
                origin=base_host(request=request, is_app=True),
            )
            # Send the model activity for webhook dispatch
            model_activity.delay(
                model_name="issue",
                model_id=str(pk),
                requested_data=accepted_data,
                current_instance=current_instance,
                actor_id=request.user.id,
                slug=slug,
                origin=base_host(request=request, is_app=True),
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @work_item_docs(
        operation_id="delete_work_item",
        summary="Delete work item",
        description="Permanently delete an existing work item from the project. Only admins or the item creator can perform this action.",  # noqa: E501
        parameters=[
            PROJECT_ID_PARAMETER,
        ],
        responses={
            204: DELETED_RESPONSE,
            403: ADMIN_ONLY_RESPONSE,
            404: WORK_ITEM_NOT_FOUND_RESPONSE,
        },
    )
    def delete(self, request, slug, project_id, pk):
        """Delete work item

        Permanently delete an existing work item from the project.
        Only admins or the item creator can perform this action.
        """
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=pk)
        if issue.created_by_id != request.user.id and (
            not ProjectMember.objects.filter(
                workspace__slug=slug,
                member=request.user,
                role=20,
                project_id=project_id,
                is_active=True,
            ).exists()
        ):
            return Response(
                {"error": "Only admin or creator can delete the work item"},
                status=status.HTTP_403_FORBIDDEN,
            )
        current_instance = json.dumps(IssueSerializer(issue).data, cls=DjangoJSONEncoder)
        issue.delete()
        issue_activity.delay(
            type="issue.activity.deleted",
            requested_data=json.dumps({"issue_id": str(pk)}),
            actor_id=str(request.user.id),
            issue_id=str(pk),
            project_id=str(project_id),
            current_instance=current_instance,
            epoch=int(timezone.now().timestamp()),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class LabelListCreateAPIEndpoint(BaseAPIView):
    """Label List and Create Endpoint"""

    serializer_class = LabelSerializer
    model = Label
    permission_classes = [ProjectMemberPermission]
    use_read_replica = True

    # Label writes are project-admin-only, matching the app API.
    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [ProjectMemberPermission()]
        return [ProjectAdminPermission()]

    def get_queryset(self):
        return (
            Label.objects.filter(workspace__slug=self.kwargs.get("slug"))
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
            )
            .filter(project__archived_at__isnull=True)
            .select_related("project")
            .select_related("workspace")
            .select_related("parent")
            .distinct()
            .order_by(self.kwargs.get("order_by", "-created_at"))
        )

    @label_docs(
        operation_id="create_label",
        description="Create a new label in the specified project with name, color, and description.",
        request=OpenApiRequest(
            request=LabelCreateUpdateSerializer,
            examples=[LABEL_CREATE_EXAMPLE],
        ),
        responses={
            201: OpenApiResponse(
                description="Label created successfully",
                response=LabelSerializer,
                examples=[LABEL_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            409: LABEL_NAME_EXISTS_RESPONSE,
        },
    )
    def post(self, request, slug, project_id):
        """Create label

        Create a new label in the specified project with name, color, and description.
        Supports external ID tracking for integration purposes.
        """
        try:
            serializer = LabelCreateUpdateSerializer(data=request.data)
            if serializer.is_valid():
                if (
                    request.data.get("external_id")
                    and request.data.get("external_source")
                    and Label.objects.filter(
                        project_id=project_id,
                        workspace__slug=slug,
                        external_source=request.data.get("external_source"),
                        external_id=request.data.get("external_id"),
                    ).exists()
                ):
                    label = Label.objects.filter(
                        workspace__slug=slug,
                        project_id=project_id,
                        external_id=request.data.get("external_id"),
                        external_source=request.data.get("external_source"),
                    ).first()
                    return Response(
                        {
                            "error": "Label with the same external id and external source already exists",
                            "id": str(label.id),
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

                serializer.save(project_id=project_id)
                label = Label.objects.get(pk=serializer.instance.id)
                serializer = LabelSerializer(label)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except IntegrityError:
            label = Label.objects.filter(
                workspace__slug=slug,
                project_id=project_id,
                name=request.data.get("name"),
            ).first()
            return Response(
                {
                    "error": "Label with the same name already exists in the project",
                    "id": str(label.id),
                },
                status=status.HTTP_409_CONFLICT,
            )

    @label_docs(
        operation_id="list_labels",
        description="Retrieve all labels in a project. Supports filtering by name and color.",
        parameters=[
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
            ORDER_BY_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
        ],
        responses={
            200: create_paginated_response(
                LabelSerializer,
                "PaginatedLabelResponse",
                "Paginated list of labels",
                "Paginated Labels",
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: PROJECT_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id):
        """List labels

        Retrieve all labels in the project.
        """
        return self.paginate(
            request=request,
            queryset=(self.get_queryset()),
            on_results=lambda labels: LabelSerializer(
                labels, many=True, fields=self.fields, expand=self.expand, context={"request": self.request}
            ).data,
        )


class LabelDetailAPIEndpoint(LabelListCreateAPIEndpoint):
    """Label Detail Endpoint"""

    serializer_class = LabelSerializer
    model = Label
    permission_classes = [ProjectMemberPermission]
    use_read_replica = True

    @label_docs(
        operation_id="get_labels",
        description="Retrieve details of a specific label.",
        parameters=[
            LABEL_ID_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(
                description="Labels",
                response=LabelSerializer,
                examples=[LABEL_EXAMPLE],
            ),
            404: LABEL_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, pk):
        """Retrieve label

        Retrieve details of a specific label.
        """
        label = self.get_queryset().get(pk=pk)
        serializer = LabelSerializer(label)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @label_docs(
        operation_id="update_label",
        description="Partially update an existing label's properties like name, color, or description.",
        parameters=[
            LABEL_ID_PARAMETER,
        ],
        request=OpenApiRequest(
            request=LabelCreateUpdateSerializer,
            examples=[LABEL_UPDATE_EXAMPLE],
        ),
        responses={
            200: OpenApiResponse(
                description="Label updated successfully",
                response=LabelSerializer,
                examples=[LABEL_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: LABEL_NOT_FOUND_RESPONSE,
            409: EXTERNAL_ID_EXISTS_RESPONSE,
        },
    )
    def patch(self, request, slug, project_id, pk):
        """Update label

        Partially update an existing label's properties like name, color, or description.
        Validates external ID uniqueness if provided.
        """
        label = self.get_queryset().get(pk=pk)
        serializer = LabelCreateUpdateSerializer(label, data=request.data, partial=True)
        if serializer.is_valid():
            if (
                request.data.get("external_id")
                and request.data.get("external_source")
                and Label.objects.filter(
                    project_id=project_id,
                    workspace__slug=slug,
                    external_source=request.data.get("external_source"),
                    external_id=request.data.get("external_id"),
                )
                .exclude(id=pk)
                .exists()
            ):
                return Response(
                    {
                        "error": "Label with the same external id and external source already exists",
                        "id": str(label.id),
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            serializer.save()
            label = Label.objects.get(pk=serializer.instance.id)
            serializer = LabelSerializer(label)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @label_docs(
        operation_id="delete_label",
        description="Permanently remove a label from the project. This action cannot be undone.",
        parameters=[
            LABEL_ID_PARAMETER,
        ],
        responses={
            204: DELETED_RESPONSE,
            404: LABEL_NOT_FOUND_RESPONSE,
        },
    )
    def delete(self, request, slug, project_id, pk):
        """Delete label

        Permanently remove a label from the project.
        This action cannot be undone.
        """
        label = self.get_queryset().get(pk=pk)
        label.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class IssueLinkListCreateAPIEndpoint(BaseAPIView):
    """Work Item Link List and Create Endpoint"""

    serializer_class = IssueLinkSerializer
    model = IssueLink
    permission_classes = [ProjectEntityPermission]
    use_read_replica = True

    def get_queryset(self):
        slug = self.kwargs.get("slug")
        issue = Issue.objects.get(
            workspace__slug=slug,
            project_id=self.kwargs.get("project_id"),
            pk=self.kwargs.get("issue_id"),
        )
        if guest_cannot_view_issue(self.request.user.id, issue, slug):
            raise Issue.DoesNotExist()
        return (
            IssueLink.objects.filter(workspace__slug=slug)
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(issue_id=self.kwargs.get("issue_id"))
            .filter(
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
            )
            .filter(project__archived_at__isnull=True)
            .order_by(self.kwargs.get("order_by", "-created_at"))
            .distinct()
        )

    @issue_link_docs(
        operation_id="list_work_item_links",
        description="Retrieve all links associated with a work item. Supports filtering by URL, title, and metadata.",
        parameters=[
            ISSUE_ID_PARAMETER,
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
            ORDER_BY_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
        ],
        responses={
            200: create_paginated_response(
                IssueLinkSerializer,
                "PaginatedIssueLinkResponse",
                "Paginated list of work item links",
                "Paginated Work Item Links",
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, issue_id):
        """List work item links

        Retrieve all links associated with a work item.
        """
        return self.paginate(
            request=request,
            queryset=(self.get_queryset()),
            on_results=lambda issue_links: (
                IssueLinkSerializer(
                    issue_links, many=True, fields=self.fields, expand=self.expand, context={"request": self.request}
                ).data
            ),
        )

    @issue_link_docs(
        operation_id="create_work_item_link",
        description="Add a new external link to a work item with URL, title, and metadata.",
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        request=OpenApiRequest(
            request=IssueLinkCreateSerializer,
            examples=[ISSUE_LINK_CREATE_EXAMPLE],
        ),
        responses={
            201: OpenApiResponse(
                description="Work item link created successfully",
                response=IssueLinkSerializer,
                examples=[ISSUE_LINK_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def post(self, request, slug, project_id, issue_id):
        """Create issue link

        Add a new external link to a work item with URL, title, and metadata.
        Automatically tracks link creation activity.
        """
        Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
        serializer = IssueLinkCreateSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(project_id=project_id, issue_id=issue_id)
            crawl_work_item_link_title.delay(serializer.instance.id, serializer.instance.url)
            link = IssueLink.objects.get(pk=serializer.instance.id)
            issue_activity.delay(
                type="link.activity.created",
                requested_data=json.dumps(serializer.data, cls=DjangoJSONEncoder),
                issue_id=str(self.kwargs.get("issue_id")),
                project_id=str(self.kwargs.get("project_id")),
                actor_id=str(link.created_by_id),
                current_instance=None,
                epoch=int(timezone.now().timestamp()),
            )
            serializer = IssueLinkSerializer(link)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class IssueLinkDetailAPIEndpoint(BaseAPIView):
    """Issue Link Detail Endpoint"""

    permission_classes = [ProjectEntityPermission]

    model = IssueLink
    serializer_class = IssueLinkSerializer
    use_read_replica = True

    def get_queryset(self):
        slug = self.kwargs.get("slug")
        issue = Issue.objects.get(
            workspace__slug=slug,
            project_id=self.kwargs.get("project_id"),
            pk=self.kwargs.get("issue_id"),
        )
        if guest_cannot_view_issue(self.request.user.id, issue, slug):
            raise Issue.DoesNotExist()
        return (
            IssueLink.objects.filter(workspace__slug=slug)
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(issue_id=self.kwargs.get("issue_id"))
            .filter(
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
            )
            .filter(project__archived_at__isnull=True)
            .order_by(self.kwargs.get("order_by", "-created_at"))
            .distinct()
        )

    @issue_link_docs(
        operation_id="retrieve_work_item_link",
        description="Retrieve details of a specific work item link.",
        parameters=[
            ISSUE_ID_PARAMETER,
            LINK_ID_PARAMETER,
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
        ],
        responses={
            200: create_paginated_response(
                IssueLinkSerializer,
                "PaginatedIssueLinkDetailResponse",
                "Work item link details or paginated list",
                "Work Item Link Details",
            ),
            404: OpenApiResponse(description="Issue not found"),
        },
    )
    def get(self, request, slug, project_id, issue_id, pk):
        """Retrieve work item link

        Retrieve details of a specific work item link.
        """
        if pk is None:
            issue_links = self.get_queryset()
            serializer = IssueLinkSerializer(
                issue_links, fields=self.fields, expand=self.expand, context={"request": self.request}
            )
            return self.paginate(
                request=request,
                queryset=(self.get_queryset()),
                on_results=lambda issue_links: (
                    IssueLinkSerializer(
                        issue_links,
                        many=True,
                        fields=self.fields,
                        expand=self.expand,
                        context={"request": self.request},
                    ).data
                ),
            )
        issue_link = self.get_queryset().get(pk=pk)
        serializer = IssueLinkSerializer(
            issue_link, fields=self.fields, expand=self.expand, context={"request": self.request}
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    @issue_link_docs(
        operation_id="update_issue_link",
        description="Modify the URL, title, or metadata of an existing issue link.",
        parameters=[
            ISSUE_ID_PARAMETER,
            LINK_ID_PARAMETER,
        ],
        request=OpenApiRequest(
            request=IssueLinkUpdateSerializer,
            examples=[ISSUE_LINK_UPDATE_EXAMPLE],
        ),
        responses={
            200: OpenApiResponse(
                description="Issue link updated successfully",
                response=IssueLinkSerializer,
                examples=[ISSUE_LINK_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: LINK_NOT_FOUND_RESPONSE,
        },
    )
    def patch(self, request, slug, project_id, issue_id, pk):
        """Update issue link

        Modify the URL, title, or metadata of an existing issue link.
        Tracks all changes in issue activity logs.
        """
        issue_link = IssueLink.objects.get(workspace__slug=slug, project_id=project_id, issue_id=issue_id, pk=pk)
        requested_data = json.dumps(request.data, cls=DjangoJSONEncoder)
        current_instance = json.dumps(IssueLinkSerializer(issue_link).data, cls=DjangoJSONEncoder)
        previous_url = issue_link.url
        serializer = IssueLinkSerializer(issue_link, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            updated_url = serializer.data.get("url")
            if updated_url and updated_url != previous_url:
                crawl_work_item_link_title.delay(serializer.data.get("id"), updated_url)
            issue_activity.delay(
                type="link.activity.updated",
                requested_data=requested_data,
                actor_id=str(request.user.id),
                issue_id=str(issue_id),
                project_id=str(project_id),
                current_instance=current_instance,
                epoch=int(timezone.now().timestamp()),
            )
            serializer = IssueLinkSerializer(issue_link)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @issue_link_docs(
        operation_id="delete_work_item_link",
        description="Permanently remove an external link from a work item.",
        parameters=[
            ISSUE_ID_PARAMETER,
            LINK_ID_PARAMETER,
        ],
        responses={
            204: OpenApiResponse(description="Work item link deleted successfully"),
            404: OpenApiResponse(description="Work item link not found"),
        },
    )
    def delete(self, request, slug, project_id, issue_id, pk):
        """Delete work item link

        Permanently remove an external link from a work item.
        Records deletion activity for audit purposes.
        """
        issue_link = IssueLink.objects.get(workspace__slug=slug, project_id=project_id, issue_id=issue_id, pk=pk)
        current_instance = json.dumps(IssueLinkSerializer(issue_link).data, cls=DjangoJSONEncoder)
        issue_activity.delay(
            type="link.activity.deleted",
            requested_data=json.dumps({"link_id": str(pk)}),
            actor_id=str(request.user.id),
            issue_id=str(issue_id),
            project_id=str(project_id),
            current_instance=current_instance,
            epoch=int(timezone.now().timestamp()),
        )
        issue_link.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class IssueCommentListCreateAPIEndpoint(BaseAPIView):
    """Issue Comment List and Create Endpoint"""

    serializer_class = IssueCommentSerializer
    model = IssueComment
    webhook_event = "issue_comment"
    permission_classes = [ProjectLitePermission]
    use_read_replica = True

    def get_queryset(self):
        slug = self.kwargs.get("slug")
        issue = Issue.objects.get(
            workspace__slug=slug,
            project_id=self.kwargs.get("project_id"),
            pk=self.kwargs.get("issue_id"),
        )
        if guest_cannot_view_issue(self.request.user.id, issue, slug):
            raise Issue.DoesNotExist()
        return (
            IssueComment.objects.filter(workspace__slug=slug)
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(issue_id=self.kwargs.get("issue_id"))
            .filter(
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
            )
            .filter(project__archived_at__isnull=True)
            .select_related("workspace", "project", "issue", "actor")
            .annotate(
                is_member=Exists(
                    ProjectMember.objects.filter(
                        workspace__slug=slug,
                        project_id=self.kwargs.get("project_id"),
                        member_id=self.request.user.id,
                        is_active=True,
                    )
                )
            )
            .order_by(self.kwargs.get("order_by", "-created_at"))
            .distinct()
        )

    @issue_comment_docs(
        operation_id="list_work_item_comments",
        description="Retrieve all comments for a work item.",
        parameters=[
            ISSUE_ID_PARAMETER,
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
            ORDER_BY_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
        ],
        responses={
            200: create_paginated_response(
                IssueCommentSerializer,
                "PaginatedIssueCommentResponse",
                "Paginated list of work item comments",
                "Paginated Work Item Comments",
            ),
            404: OpenApiResponse(description="Issue not found"),
        },
    )
    def get(self, request, slug, project_id, issue_id):
        """List work item comments

        Retrieve all comments for a work item.
        """
        return self.paginate(
            request=request,
            queryset=(self.get_queryset()),
            on_results=lambda issue_comments: (
                IssueCommentSerializer(
                    issue_comments, many=True, fields=self.fields, expand=self.expand, context={"request": self.request}
                ).data
            ),
        )

    @issue_comment_docs(
        operation_id="create_work_item_comment",
        description="Add a new comment to a work item with HTML content.",
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        request=OpenApiRequest(
            request=IssueCommentCreateSerializer,
            examples=[ISSUE_COMMENT_CREATE_EXAMPLE],
        ),
        responses={
            201: OpenApiResponse(
                description="Work item comment created successfully",
                response=IssueCommentSerializer,
                examples=[ISSUE_COMMENT_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
            409: EXTERNAL_ID_EXISTS_RESPONSE,
        },
    )
    def post(self, request, slug, project_id, issue_id):
        """Create work item comment

        Add a new comment to a work item with HTML content.
        Supports external ID tracking for integration purposes.
        """
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        # Validation check if the issue already exists
        if (
            request.data.get("external_id")
            and request.data.get("external_source")
            and IssueComment.objects.filter(
                project_id=project_id,
                workspace__slug=slug,
                external_source=request.data.get("external_source"),
                external_id=request.data.get("external_id"),
            ).exists()
        ):
            issue_comment = IssueComment.objects.filter(
                workspace__slug=slug,
                project_id=project_id,
                external_id=request.data.get("external_id"),
                external_source=request.data.get("external_source"),
            ).first()
            return Response(
                {
                    "error": "Work item comment with the same external id and external source already exists",
                    "id": str(issue_comment.id),
                },
                status=status.HTTP_409_CONFLICT,
            )

        serializer = IssueCommentCreateSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(project_id=project_id, issue_id=issue_id, actor=request.user)
            issue_comment = IssueComment.objects.get(pk=serializer.instance.id)

            issue_activity.delay(
                type="comment.activity.created",
                requested_data=json.dumps(serializer.data, cls=DjangoJSONEncoder),
                actor_id=str(issue_comment.created_by_id),
                issue_id=str(self.kwargs.get("issue_id")),
                project_id=str(self.kwargs.get("project_id")),
                current_instance=None,
                epoch=int(timezone.now().timestamp()),
            )

            # Send the model activity
            model_activity.delay(
                model_name="issue_comment",
                model_id=str(serializer.instance.id),
                requested_data=request.data,
                current_instance=None,
                actor_id=request.user.id,
                slug=slug,
                origin=base_host(request=request, is_app=True),
            )

            serializer = IssueCommentSerializer(issue_comment)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class IssueCommentDetailAPIEndpoint(BaseAPIView):
    """Work Item Comment Detail Endpoint"""

    serializer_class = IssueCommentSerializer
    model = IssueComment
    webhook_event = "issue_comment"
    permission_classes = [ProjectLitePermission]
    use_read_replica = True

    def get_queryset(self):
        slug = self.kwargs.get("slug")
        issue = Issue.objects.get(
            workspace__slug=slug,
            project_id=self.kwargs.get("project_id"),
            pk=self.kwargs.get("issue_id"),
        )
        if guest_cannot_view_issue(self.request.user.id, issue, slug):
            raise Issue.DoesNotExist()
        return (
            IssueComment.objects.filter(workspace__slug=slug)
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(issue_id=self.kwargs.get("issue_id"))
            .filter(
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
            )
            .filter(project__archived_at__isnull=True)
            .select_related("workspace", "project", "issue", "actor")
            .annotate(
                is_member=Exists(
                    ProjectMember.objects.filter(
                        workspace__slug=slug,
                        project_id=self.kwargs.get("project_id"),
                        member_id=self.request.user.id,
                        is_active=True,
                    )
                )
            )
            .order_by(self.kwargs.get("order_by", "-created_at"))
            .distinct()
        )

    @issue_comment_docs(
        operation_id="retrieve_work_item_comment",
        description="Retrieve details of a specific comment.",
        parameters=[
            ISSUE_ID_PARAMETER,
            COMMENT_ID_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(
                description="Work item comments",
                response=IssueCommentSerializer,
                examples=[ISSUE_COMMENT_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, issue_id, pk):
        """Retrieve issue comment

        Retrieve details of a specific comment.
        """
        issue_comment = self.get_queryset().get(pk=pk)
        serializer = IssueCommentSerializer(
            issue_comment, fields=self.fields, expand=self.expand, context={"request": self.request}
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    @issue_comment_docs(
        operation_id="update_work_item_comment",
        description="Modify the content of an existing comment on a work item.",
        parameters=[
            ISSUE_ID_PARAMETER,
            COMMENT_ID_PARAMETER,
        ],
        request=OpenApiRequest(
            request=IssueCommentCreateSerializer,
            examples=[ISSUE_COMMENT_UPDATE_EXAMPLE],
        ),
        responses={
            200: OpenApiResponse(
                description="Work item comment updated successfully",
                response=IssueCommentSerializer,
                examples=[ISSUE_COMMENT_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            403: FORBIDDEN_RESPONSE,
            404: COMMENT_NOT_FOUND_RESPONSE,
            409: EXTERNAL_ID_EXISTS_RESPONSE,
        },
    )
    def patch(self, request, slug, project_id, issue_id, pk):
        """Update work item comment

        Modify the content of an existing comment on a work item.
        Validates external ID uniqueness if provided.
        """
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
        # admins (including a workspace admin with a project GUEST role) skip the guest visibility gate
        is_admin = is_project_or_workspace_admin(request.user.id, project_id, slug)
        if not is_admin and guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()
        issue_comment = IssueComment.objects.get(workspace__slug=slug, project_id=project_id, issue_id=issue_id, pk=pk)
        if not (
            (issue_comment.created_by_id == request.user.id and is_active_project_member(request.user.id, project_id))
            or is_admin
        ):
            return Response(
                {"error": "You are not allowed to edit this comment"},
                status=status.HTTP_403_FORBIDDEN,
            )
        requested_data = json.dumps(self.request.data, cls=DjangoJSONEncoder)
        current_instance = json.dumps(IssueCommentSerializer(issue_comment).data, cls=DjangoJSONEncoder)

        # Validation check if the issue already exists
        if (
            request.data.get("external_id")
            and (issue_comment.external_id != str(request.data.get("external_id")))
            and IssueComment.objects.filter(
                project_id=project_id,
                workspace__slug=slug,
                external_source=request.data.get("external_source", issue_comment.external_source),
                external_id=request.data.get("external_id"),
            ).exists()
        ):
            return Response(
                {
                    "error": "Work item comment with the same external id and external source already exists",
                    "id": str(issue_comment.id),
                },
                status=status.HTTP_409_CONFLICT,
            )

        serializer = IssueCommentCreateSerializer(issue_comment, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            issue_activity.delay(
                type="comment.activity.updated",
                requested_data=requested_data,
                actor_id=str(request.user.id),
                issue_id=str(issue_id),
                project_id=str(project_id),
                current_instance=current_instance,
                epoch=int(timezone.now().timestamp()),
            )
            # Send the model activity
            model_activity.delay(
                model_name="issue_comment",
                model_id=str(pk),
                requested_data=request.data,
                current_instance=current_instance,
                actor_id=request.user.id,
                slug=slug,
                origin=base_host(request=request, is_app=True),
            )

            issue_comment = IssueComment.objects.get(pk=serializer.instance.id)
            serializer = IssueCommentSerializer(issue_comment)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @issue_comment_docs(
        operation_id="delete_work_item_comment",
        description="Permanently remove a comment from a work item. Records deletion activity for audit purposes.",
        parameters=[
            ISSUE_ID_PARAMETER,
            COMMENT_ID_PARAMETER,
        ],
        responses={
            204: OpenApiResponse(description="Work item comment deleted successfully"),
            403: FORBIDDEN_RESPONSE,
            404: COMMENT_NOT_FOUND_RESPONSE,
        },
    )
    def delete(self, request, slug, project_id, issue_id, pk):
        """Delete issue comment

        Permanently remove a comment from a work item.
        Records deletion activity for audit purposes.
        """
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
        # admins (including a workspace admin with a project GUEST role) skip the guest visibility gate
        is_admin = is_project_or_workspace_admin(request.user.id, project_id, slug)
        if not is_admin and guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()
        issue_comment = IssueComment.objects.get(workspace__slug=slug, project_id=project_id, issue_id=issue_id, pk=pk)
        if not (
            (issue_comment.created_by_id == request.user.id and is_active_project_member(request.user.id, project_id))
            or is_admin
        ):
            return Response(
                {"error": "You are not allowed to delete this comment"},
                status=status.HTTP_403_FORBIDDEN,
            )
        current_instance = json.dumps(IssueCommentSerializer(issue_comment).data, cls=DjangoJSONEncoder)
        issue_comment.delete()
        issue_activity.delay(
            type="comment.activity.deleted",
            requested_data=json.dumps({"comment_id": str(pk)}),
            actor_id=str(request.user.id),
            issue_id=str(issue_id),
            project_id=str(project_id),
            current_instance=current_instance,
            epoch=int(timezone.now().timestamp()),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class IssueActivityListAPIEndpoint(BaseAPIView):
    permission_classes = [ProjectEntityPermission]
    use_read_replica = True

    @issue_activity_docs(
        operation_id="list_work_item_activities",
        description="Retrieve all activities for a work item. Supports filtering by activity type and date range.",
        parameters=[
            ISSUE_ID_PARAMETER,
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
            ORDER_BY_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
        ],
        responses={
            200: create_paginated_response(
                IssueActivitySerializer,
                "PaginatedIssueActivityResponse",
                "Paginated list of issue activities",
                "Paginated Issue Activities",
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, issue_id):
        """List issue activities

        Retrieve chronological activity logs for an issue.
        Excludes comment, vote, reaction, and draft activities.
        """
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        issue_activities = (
            IssueActivity.objects.filter(issue_id=issue_id, workspace__slug=slug, project_id=project_id)
            .filter(
                ~Q(field__in=["comment", "vote", "reaction", "draft"]),
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
            )
            .filter(project__archived_at__isnull=True)
            .select_related("actor", "workspace", "issue", "project")
        ).order_by(
            sanitize_order_by(request.GET.get("order_by", "created_at"), ACTIVITY_ORDER_BY_ALLOWLIST, "created_at")
        )

        return self.paginate(
            request=request,
            queryset=(issue_activities),
            on_results=lambda issue_activity: (
                IssueActivitySerializer(
                    issue_activity, many=True, fields=self.fields, expand=self.expand, context={"request": self.request}
                ).data
            ),
        )


class IssueActivityDetailAPIEndpoint(BaseAPIView):
    """Issue Activity Detail Endpoint"""

    permission_classes = [ProjectEntityPermission]
    use_read_replica = True

    @issue_activity_docs(
        operation_id="retrieve_work_item_activity",
        description="Retrieve details of a specific activity.",
        parameters=[
            ISSUE_ID_PARAMETER,
            ACTIVITY_ID_PARAMETER,
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
            ORDER_BY_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
        ],
        responses={
            200: create_paginated_response(
                IssueActivitySerializer,
                "PaginatedIssueActivityDetailResponse",
                "Paginated list of work item activities",
                "Work Item Activity Details",
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, issue_id, pk):
        """Retrieve issue activity

        Retrieve details of a specific activity.
        Excludes comment, vote, reaction, and draft activities.
        """
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        issue_activity = (
            (
                IssueActivity.objects.filter(issue_id=issue_id, workspace__slug=slug, project_id=project_id, id=pk)
                .filter(
                    ~Q(field__in=["comment", "vote", "reaction", "draft"]),
                    project__project_projectmember__member=self.request.user,
                    project__project_projectmember__is_active=True,
                )
                .filter(project__archived_at__isnull=True)
                .select_related("actor", "workspace", "issue", "project")
            )
            .order_by(
                sanitize_order_by(request.GET.get("order_by", "created_at"), ACTIVITY_ORDER_BY_ALLOWLIST, "created_at")
            )
            .first()
        )

        if not issue_activity:
            return Response({"message": "Activity not found.", "code": "NOT_FOUND"}, status=status.HTTP_404_NOT_FOUND)

        return Response(
            IssueActivitySerializer(
                issue_activity, fields=self.fields, expand=self.expand, context={"request": self.request}
            ).data,
            status=status.HTTP_200_OK,
        )


class IssueAttachmentListCreateAPIEndpoint(BaseAPIView):
    """Issue Attachment List and Create Endpoint"""

    serializer_class = IssueAttachmentSerializer
    model = FileAsset
    use_read_replica = True

    @issue_attachment_docs(
        operation_id="create_work_item_attachment",
        description="Generate presigned URL for uploading file attachments to a work item.",
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        request=OpenApiRequest(
            request=IssueAttachmentUploadSerializer,
            examples=[ISSUE_ATTACHMENT_UPLOAD_EXAMPLE],
        ),
        responses={
            200: OpenApiResponse(
                description="Presigned download URL generated successfully",
                examples=[
                    OpenApiExample(
                        name="Work Item Attachment Response",
                        value={
                            "upload_data": {
                                "url": "https://s3.amazonaws.com/bucket/file.pdf?signed-url",
                                "fields": {
                                    "key": "file.pdf",
                                    "AWSAccessKeyId": "AKIAIOSFODNN7EXAMPLE",
                                    "policy": "EXAMPLE",
                                    "signature": "EXAMPLE",
                                    "acl": "public-read",
                                    "Content-Type": "application/pdf",
                                },
                            },
                            "asset_id": "550e8400-e29b-41d4-a716-446655440000",
                            "asset_url": "https://s3.amazonaws.com/bucket/file.pdf?signed-url",
                            "attachment": {
                                "id": "550e8400-e29b-41d4-a716-446655440000",
                                "name": "file.pdf",
                                "type": "application/pdf",
                                "size": 1234567890,
                                "url": "https://s3.amazonaws.com/bucket/file.pdf?signed-url",
                            },
                        },
                    )
                ],
            ),
            400: OpenApiResponse(
                description="Validation error",
                examples=[
                    OpenApiExample(
                        name="Missing required fields",
                        value={
                            "error": "Name and size are required fields.",
                            "status": False,
                        },
                    ),
                    OpenApiExample(
                        name="Invalid file type",
                        value={"error": "Invalid file type.", "status": False},
                    ),
                ],
            ),
            404: OpenApiResponse(
                description="Issue or Project or Workspace not found",
                examples=[
                    OpenApiExample(
                        name="Workspace not found",
                        value={"error": "Workspace not found"},
                    ),
                    OpenApiExample(name="Project not found", value={"error": "Project not found"}),
                    OpenApiExample(name="Issue not found", value={"error": "Issue not found"}),
                ],
            ),
        },
    )
    def post(self, request, slug, project_id, issue_id):
        """Create work item attachment

        Generate presigned URL for uploading file attachments to a work item.
        Validates file type and size before creating the attachment record.
        """
        issue = Issue.objects.get(pk=issue_id, workspace__slug=slug, project_id=project_id)
        # uploading requires active project membership, even for the work item's creator
        if not user_has_issue_permission(
            request.user.id,
            project_id=project_id,
            allowed_roles=[ROLE.ADMIN.value, ROLE.MEMBER.value, ROLE.GUEST.value],
        ):
            return Response(
                {"error": "You are not allowed to upload this attachment"},
                status=status.HTTP_403_FORBIDDEN,
            )

        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        name = sanitize_filename(request.data.get("name"))
        type = request.data.get("type", False)
        # Clients may send size as a numeric string ("53314").
        # 1e400 parses as inf (OverflowError). Non-positive values must not
        # reach the S3 content-length-range, which is [1, size].
        try:
            size = int(request.data.get("size") or 0)
        except (TypeError, ValueError, OverflowError):
            size = 0
        external_id = request.data.get("external_id")
        external_source = request.data.get("external_source")

        # Check if the request is valid
        if not name or size <= 0:
            return Response(
                {"error": "Invalid request.", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        size_limit = min(size, settings.FILE_SIZE_LIMIT)

        if not type or type not in settings.ATTACHMENT_MIME_TYPES:
            return Response(
                {"error": "Invalid file type.", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get the workspace
        workspace = Workspace.objects.get(slug=slug)

        # asset key
        asset_key = f"{workspace.id}/{uuid.uuid4().hex}-{name}"

        if (
            request.data.get("external_id")
            and request.data.get("external_source")
            and FileAsset.objects.filter(
                project_id=project_id,
                workspace__slug=slug,
                external_source=request.data.get("external_source"),
                external_id=request.data.get("external_id"),
                issue_id=issue_id,
                entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
            ).exists()
        ):
            asset = FileAsset.objects.filter(
                project_id=project_id,
                workspace__slug=slug,
                external_source=request.data.get("external_source"),
                external_id=request.data.get("external_id"),
                issue_id=issue_id,
                entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
            ).first()
            return Response(
                {
                    "error": "Issue with the same external id and external source already exists",
                    "id": str(asset.id),
                },
                status=status.HTTP_409_CONFLICT,
            )

        # Create a File Asset
        asset = FileAsset.objects.create(
            attributes={"name": name, "type": type, "size": size_limit},
            asset=asset_key,
            size=size_limit,
            workspace_id=workspace.id,
            created_by=request.user,
            issue_id=issue_id,
            project_id=project_id,
            entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
            external_id=external_id,
            external_source=external_source,
        )

        # Get the presigned URL
        storage = S3Storage(request=request)
        # Generate a presigned URL to share an S3 object
        presigned_url = storage.generate_presigned_post(object_name=asset_key, file_type=type, file_size=size_limit)
        # Return the presigned URL
        return Response(
            {
                "upload_data": presigned_url,
                "asset_id": str(asset.id),
                "attachment": IssueAttachmentSerializer(asset).data,
                "asset_url": asset.asset_url,
            },
            status=status.HTTP_200_OK,
        )

    @issue_attachment_docs(
        operation_id="list_work_item_attachments",
        description="Retrieve all attachments for a work item.",
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(
                description="Work item attachment",
                response=IssueAttachmentSerializer,
                examples=[ISSUE_ATTACHMENT_EXAMPLE],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: ATTACHMENT_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, issue_id):
        """List issue attachments

        List all attachments for an issue.
        """
        # Reading attachments requires active project membership
        if not user_has_issue_permission(request.user.id, project_id=project_id):
            return Response(
                {"error": "You are not allowed to view these attachments"},
                status=status.HTTP_403_FORBIDDEN,
            )

        issue = Issue.objects.get(pk=issue_id, workspace__slug=slug, project_id=project_id)
        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        # Get all the attachments
        issue_attachments = FileAsset.objects.filter(
            issue_id=issue_id,
            entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
            workspace__slug=slug,
            project_id=project_id,
            is_uploaded=True,
        )
        # Serialize the attachments
        serializer = IssueAttachmentSerializer(issue_attachments, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class IssueAttachmentDetailAPIEndpoint(BaseAPIView):
    """Issue Attachment Detail Endpoint"""

    serializer_class = IssueAttachmentSerializer
    model = FileAsset
    use_read_replica = True

    @issue_attachment_docs(
        operation_id="delete_work_item_attachment",
        description="Permanently remove an attachment from a work item. Records deletion activity for audit purposes.",
        parameters=[
            ATTACHMENT_ID_PARAMETER,
        ],
        responses={
            204: OpenApiResponse(description="Work item attachment deleted successfully"),
            403: FORBIDDEN_RESPONSE,
            404: ATTACHMENT_NOT_FOUND_RESPONSE,
        },
    )
    def delete(self, request, slug, project_id, issue_id, pk):
        """Delete work item attachment

        Soft delete an attachment from a work item by marking it as deleted.
        Records deletion activity and triggers metadata cleanup.
        """
        issue = Issue.objects.get(pk=issue_id, workspace__slug=slug, project_id=project_id)
        # admins (including a workspace admin with a project GUEST role) skip the guest visibility gate
        is_admin = is_project_or_workspace_admin(request.user.id, project_id, slug)
        if not is_admin and guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        issue_attachment = FileAsset.objects.get(
            id=pk,
            workspace__slug=slug,
            project_id=project_id,
            issue_id=issue_id,
            entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
        )

        # only the attachment's creator (while still an active project member)
        # or an admin may delete it
        if not (
            (
                issue_attachment.created_by_id == request.user.id
                and is_active_project_member(request.user.id, project_id)
            )
            or is_admin
        ):
            return Response(
                {"error": "You are not allowed to delete this attachment"},
                status=status.HTTP_403_FORBIDDEN,
            )

        issue_attachment.is_deleted = True
        issue_attachment.deleted_at = timezone.now()
        issue_attachment.save()

        issue_activity.delay(
            type="attachment.activity.deleted",
            requested_data=None,
            actor_id=str(self.request.user.id),
            issue_id=str(issue_id),
            project_id=str(project_id),
            current_instance=None,
            epoch=int(timezone.now().timestamp()),
            notification=True,
            origin=base_host(request=request, is_app=True),
        )

        # Get the storage metadata
        if not issue_attachment.storage_metadata:
            get_asset_object_metadata.delay(str(issue_attachment.id))
        issue_attachment.save()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @issue_attachment_docs(
        operation_id="retrieve_work_item_attachment",
        description="Download attachment file. Returns a redirect to the presigned download URL.",
        parameters=[
            ATTACHMENT_ID_PARAMETER,
        ],
        responses={
            302: OpenApiResponse(
                description="Redirect to presigned download URL",
            ),
            400: OpenApiResponse(
                description="Asset not uploaded",
                response={
                    "type": "object",
                    "properties": {
                        "error": {
                            "type": "string",
                            "description": "Error message",
                            "example": "The asset is not uploaded.",
                        },
                        "status": {
                            "type": "boolean",
                            "description": "Request status",
                            "example": False,
                        },
                    },
                },
                examples=[ISSUE_ATTACHMENT_NOT_UPLOADED_EXAMPLE],
            ),
            404: ATTACHMENT_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, issue_id, pk):
        """Retrieve work item attachment

        Retrieve details of a specific attachment.
        """
        # if the user is part of the project then allow the download
        if not user_has_issue_permission(request.user.id, project_id=project_id):
            return Response(
                {"error": "You are not allowed to download this attachment"},
                status=status.HTTP_403_FORBIDDEN,
            )

        issue = Issue.objects.get(pk=issue_id, workspace__slug=slug, project_id=project_id)
        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        # Get the asset
        asset = FileAsset.objects.get(
            id=pk,
            workspace__slug=slug,
            project_id=project_id,
            issue_id=issue_id,
            entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
        )

        # Check if the asset is uploaded
        if not asset.is_uploaded:
            return Response(
                {"error": "The asset is not uploaded.", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        storage = S3Storage(request=request)
        presigned_url = storage.generate_presigned_url(
            object_name=asset.asset.name,
            disposition="attachment",
            filename=asset.attributes.get("name"),
        )
        return HttpResponseRedirect(presigned_url)

    @issue_attachment_docs(
        operation_id="upload_work_item_attachment",
        description="Mark an attachment as uploaded after successful file transfer to storage.",
        parameters=[
            ATTACHMENT_ID_PARAMETER,
        ],
        request=OpenApiRequest(
            request={
                "application/json": {
                    "type": "object",
                    "properties": {
                        "is_uploaded": {
                            "type": "boolean",
                            "description": "Mark attachment as uploaded",
                        }
                    },
                }
            },
            examples=[ATTACHMENT_UPLOAD_CONFIRM_EXAMPLE],
        ),
        responses={
            204: OpenApiResponse(description="Work item attachment uploaded successfully"),
            400: INVALID_REQUEST_RESPONSE,
            404: ATTACHMENT_NOT_FOUND_RESPONSE,
        },
    )
    def patch(self, request, slug, project_id, issue_id, pk):
        """Confirm attachment upload

        Mark an attachment as uploaded after successful file transfer to storage.
        Triggers activity logging and metadata extraction.
        """

        issue = Issue.objects.get(pk=issue_id, workspace__slug=slug, project_id=project_id)
        # confirming an upload requires active project membership, even for the work item's creator
        if not user_has_issue_permission(
            request.user.id,
            project_id=project_id,
            allowed_roles=[ROLE.ADMIN.value, ROLE.MEMBER.value, ROLE.GUEST.value],
        ):
            return Response(
                {"error": "You are not allowed to upload this attachment"},
                status=status.HTTP_403_FORBIDDEN,
            )

        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        issue_attachment = FileAsset.objects.get(
            id=pk,
            workspace__slug=slug,
            project_id=project_id,
            issue_id=issue_id,
            entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
        )
        serializer = IssueAttachmentSerializer(issue_attachment)

        # Send this activity only if the attachment is not uploaded before
        if not issue_attachment.is_uploaded:
            issue_activity.delay(
                type="attachment.activity.created",
                requested_data=None,
                actor_id=str(self.request.user.id),
                issue_id=str(self.kwargs.get("issue_id", None)),
                project_id=str(self.kwargs.get("project_id", None)),
                current_instance=json.dumps(serializer.data, cls=DjangoJSONEncoder),
                epoch=int(timezone.now().timestamp()),
                notification=True,
                origin=base_host(request=request, is_app=True),
            )

            # Update the attachment
            issue_attachment.is_uploaded = True
            # keep the original created_by: delete permission is based on it

        # Get the storage metadata
        if not issue_attachment.storage_metadata:
            get_asset_object_metadata.delay(str(issue_attachment.id))
        issue_attachment.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class IssueSearchEndpoint(BaseAPIView):
    """Endpoint to search across multiple fields in the issues"""

    use_read_replica = True

    @extend_schema(
        operation_id="search_work_items",
        tags=["Work Items"],
        description="Perform semantic search across issue names, sequence IDs, and project identifiers.",
        parameters=[
            WORKSPACE_SLUG_PARAMETER,
            SEARCH_PARAMETER_REQUIRED,
            LIMIT_PARAMETER,
            WORKSPACE_SEARCH_PARAMETER,
            PROJECT_ID_QUERY_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(
                description="Work item search results",
                response=IssueSearchSerializer,
                examples=[ISSUE_SEARCH_EXAMPLE],
            ),
            400: BAD_SEARCH_REQUEST_RESPONSE,
            401: UNAUTHORIZED_RESPONSE,
            403: FORBIDDEN_RESPONSE,
            404: WORKSPACE_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug):
        """Search work items

        Perform semantic search across work item names, sequence IDs, and project identifiers.
        Supports workspace-wide or project-specific search with configurable result limits.
        """
        query = request.query_params.get("search", False)
        limit = request.query_params.get("limit", 10)
        workspace_search = request.query_params.get("workspace_search", "false")
        project_id = request.query_params.get("project_id", False)

        if not query:
            return Response({"issues": []}, status=status.HTTP_200_OK)

        # Build search query
        fields = ["name", "sequence_id", "project__identifier"]
        q = Q()
        for field in fields:
            if field == "sequence_id":
                # Match whole integers only (exclude decimal numbers)
                sequences = re.findall(r"\b\d+\b", query)
                for sequence_id in sequences:
                    q |= Q(**{"sequence_id": sequence_id})
            else:
                q |= Q(**{f"{field}__icontains": query})

        # Restricted guests may only search work items they created. Search
        # can span several projects, so this is a per-row EXISTS check
        # mirroring IssueDetailEndpoint.get's tiered membership check.
        visible_issue_subquery = (
            Issue.issue_objects.filter(id=OuterRef("id")).filter(visible_issue_q(self.request.user)).values("id")
        )

        # Filter issues
        issues = Issue.issue_objects.filter(
            q,
            project__archived_at__isnull=True,
            workspace__slug=slug,
        ).filter(Exists(visible_issue_subquery))

        # Apply project filter if not searching across workspace
        if workspace_search == "false" and project_id:
            issues = issues.filter(project_id=project_id)

        # Get results
        issue_results = issues.distinct().values(
            "name",
            "id",
            "sequence_id",
            "project__identifier",
            "project_id",
            "workspace__slug",
        )[: int(limit)]

        return Response({"issues": issue_results}, status=status.HTTP_200_OK)


class IssueRelationListCreateAPIEndpoint(BaseAPIView):
    """Issue Relation List and Create Endpoint"""

    serializer_class = IssueRelationSerializer
    model = IssueRelation
    permission_classes = [ProjectEntityPermission]
    use_read_replica = True

    @work_item_relation_docs(
        operation_id="list_work_item_relations",
        summary="List work item relations",
        description="Retrieve all relationships for a work item including blocking, blocked_by, duplicate, relates_to, start_before, start_after, finish_before, and finish_after relations.",  # noqa E501
        parameters=[
            ISSUE_ID_PARAMETER,
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
            ORDER_BY_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(
                description="Work item relations grouped by relation type",
                response=IssueRelationResponseSerializer,
                examples=[
                    OpenApiExample(
                        name="Work Item Relations Response",
                        value={
                            "blocking": [
                                {
                                    "project_id": "550e8400-e29b-41d4-a716-446655440010",
                                    "issue_id": "550e8400-e29b-41d4-a716-446655440000",
                                },
                                {
                                    "project_id": "550e8400-e29b-41d4-a716-446655440010",
                                    "issue_id": "550e8400-e29b-41d4-a716-446655440001",
                                },
                            ],
                            "blocked_by": [
                                {
                                    "project_id": "550e8400-e29b-41d4-a716-446655440011",
                                    "issue_id": "550e8400-e29b-41d4-a716-446655440002",
                                },
                            ],
                            "duplicate": [],
                            "relates_to": [
                                {
                                    "project_id": "550e8400-e29b-41d4-a716-446655440010",
                                    "issue_id": "550e8400-e29b-41d4-a716-446655440003",
                                },
                            ],
                            "start_after": [],
                            "start_before": [
                                {
                                    "project_id": "550e8400-e29b-41d4-a716-446655440012",
                                    "issue_id": "550e8400-e29b-41d4-a716-446655440004",
                                },
                            ],
                            "finish_after": [],
                            "finish_before": [],
                        },
                    )
                ],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, issue_id):
        """List work item relations

        Retrieve all relationships for a work item organized by relation type.
        Returns a structured response with relations grouped by type.
        """
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        # Only list related work items the caller may view.
        visible_issue_ids = Issue.objects.filter(visible_issue_q(request.user)).values("id")
        relations = IssueRelation.objects.filter(
            Q(issue_id=issue_id, related_issue_id__in=visible_issue_ids)
            | Q(related_issue_id=issue_id, issue_id__in=visible_issue_ids),
            workspace__slug=slug,
        ).values(
            "relation_type",
            "issue_id",
            "related_issue_id",
            issue_project_id=F("issue__project_id"),
            related_issue_project_id=F("related_issue__project_id"),
        )

        response_data = {
            "blocking": [],
            "blocked_by": [],
            "duplicate": [],
            "relates_to": [],
            "start_after": [],
            "start_before": [],
            "finish_after": [],
            "finish_before": [],
        }
        seen_duplicate = set()
        seen_relates_to = set()

        for rel in relations:
            rt = rel["relation_type"]
            if rt == "blocked_by":
                if str(rel["related_issue_id"]) == str(issue_id):
                    response_data["blocking"].append(
                        {"project_id": str(rel["issue_project_id"]), "issue_id": str(rel["issue_id"])}
                    )
                if str(rel["issue_id"]) == str(issue_id):
                    response_data["blocked_by"].append(
                        {"project_id": str(rel["related_issue_project_id"]), "issue_id": str(rel["related_issue_id"])}
                    )
            elif rt == "duplicate":
                if str(rel["issue_id"]) == str(issue_id) and rel["related_issue_id"] not in seen_duplicate:
                    seen_duplicate.add(rel["related_issue_id"])
                    response_data["duplicate"].append(
                        {"project_id": str(rel["related_issue_project_id"]), "issue_id": str(rel["related_issue_id"])}
                    )
                if str(rel["related_issue_id"]) == str(issue_id) and rel["issue_id"] not in seen_duplicate:
                    seen_duplicate.add(rel["issue_id"])
                    response_data["duplicate"].append(
                        {"project_id": str(rel["issue_project_id"]), "issue_id": str(rel["issue_id"])}
                    )
            elif rt == "relates_to":
                if str(rel["issue_id"]) == str(issue_id) and rel["related_issue_id"] not in seen_relates_to:
                    seen_relates_to.add(rel["related_issue_id"])
                    response_data["relates_to"].append(
                        {"project_id": str(rel["related_issue_project_id"]), "issue_id": str(rel["related_issue_id"])}
                    )
                if str(rel["related_issue_id"]) == str(issue_id) and rel["issue_id"] not in seen_relates_to:
                    seen_relates_to.add(rel["issue_id"])
                    response_data["relates_to"].append(
                        {"project_id": str(rel["issue_project_id"]), "issue_id": str(rel["issue_id"])}
                    )
            elif rt == "start_before":
                if str(rel["related_issue_id"]) == str(issue_id):
                    response_data["start_after"].append(
                        {"project_id": str(rel["issue_project_id"]), "issue_id": str(rel["issue_id"])}
                    )
                if str(rel["issue_id"]) == str(issue_id):
                    response_data["start_before"].append(
                        {"project_id": str(rel["related_issue_project_id"]), "issue_id": str(rel["related_issue_id"])}
                    )
            elif rt == "finish_before":
                if str(rel["related_issue_id"]) == str(issue_id):
                    response_data["finish_after"].append(
                        {"project_id": str(rel["issue_project_id"]), "issue_id": str(rel["issue_id"])}
                    )
                if str(rel["issue_id"]) == str(issue_id):
                    response_data["finish_before"].append(
                        {"project_id": str(rel["related_issue_project_id"]), "issue_id": str(rel["related_issue_id"])}
                    )

        return Response(response_data, status=status.HTTP_200_OK)

    @work_item_relation_docs(
        operation_id="create_work_item_relation",
        summary="Create work item relation",
        description="Create relationships between work items. Supports various relation types including blocking, blocked_by, duplicate, relates_to, start_before, start_after, finish_before, and finish_after.",  # noqa E501
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        request=OpenApiRequest(
            request=IssueRelationCreateSerializer,
            examples=[
                OpenApiExample(
                    name="Create blocking relation",
                    value={
                        "relation_type": "blocking",
                        "issues": [
                            "550e8400-e29b-41d4-a716-446655440000",
                            "550e8400-e29b-41d4-a716-446655440001",
                        ],
                    },
                )
            ],
        ),
        responses={
            201: OpenApiResponse(
                description="Work item relations created successfully",
                response=IssueRelationSerializer(many=True),
                examples=[
                    OpenApiExample(
                        name="Relations created",
                        value=[
                            {
                                "id": "550e8400-e29b-41d4-a716-446655440000",
                                "name": "Fix authentication bug",
                                "sequence_id": 42,
                                "project_id": "550e8400-e29b-41d4-a716-446655440001",
                                "relation_type": "blocked_by",
                                "state_id": "550e8400-e29b-41d4-a716-446655440002",
                                "priority": "high",
                                "created_at": "2024-01-15T10:00:00Z",
                                "updated_at": "2024-01-15T10:00:00Z",
                                "created_by": "550e8400-e29b-41d4-a716-446655440004",
                                "updated_by": "550e8400-e29b-41d4-a716-446655440004",
                            }
                        ],
                    )
                ],
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def post(self, request, slug, project_id, issue_id):
        """Create work item relation

        Create relationships between work items with specified relation type.
        Automatically tracks relation creation activity.
        """
        serializer = IssueRelationCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        refetched_relations, is_reverse = _create_issue_relations(
            request=request,
            slug=slug,
            project_id=project_id,
            issue_id=issue_id,
            relation_type=serializer.validated_data["relation_type"],
            target_issue_ids=serializer.validated_data["issues"],
        )
        refetched_relations = refetched_relations.select_related(
            "issue__state",
            "related_issue__state",
        )

        serializer_class = RelatedIssueSerializer if is_reverse else IssueRelationSerializer
        return Response(
            serializer_class(refetched_relations, many=True).data,
            status=status.HTTP_201_CREATED,
        )


DEPENDENCY_GROUPS = (
    "blocking",
    "blocked_by",
    "start_before",
    "start_after",
    "finish_before",
    "finish_after",
)
DEPENDENCY_DB_TYPES = ("blocked_by", "start_before", "finish_before")

CUSTOM_RELATION_GROUPS = (
    "relates_to",
    "duplicate",
    "implemented_by",
    "implements",
)
CUSTOM_RELATION_DB_TYPES = ("relates_to", "duplicate", "implemented_by")


def _create_issue_relations(request, slug, project_id, issue_id, relation_type, target_issue_ids):
    project = Project.objects.get(pk=project_id, workspace__slug=slug)
    # The URL issue is one side of every relation; bind it to the URL project too.
    Issue.issue_objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)

    actual_relation = get_actual_relation(relation_type)
    is_reverse = relation_type in ["blocking", "start_after", "finish_after", "implements"]

    # Relations can cross projects, so targets are scoped to the workspace and to
    # what the caller may view. Others are skipped silently so the response does
    # not reveal whether they exist.
    visible_issue_ids = Issue.objects.filter(visible_issue_q(request.user)).values("id")
    issues = list(
        Issue.issue_objects.filter(
            workspace__slug=slug,
            pk__in=target_issue_ids,
        )
        .filter(pk__in=visible_issue_ids)
        .exclude(pk=issue_id)
        .values_list("id", flat=True)
    )

    IssueRelation.objects.bulk_create(
        [
            IssueRelation(
                issue_id=(issue if is_reverse else issue_id),
                related_issue_id=(issue_id if is_reverse else issue),
                relation_type=actual_relation,
                project_id=project_id,
                workspace_id=project.workspace_id,
                created_by=request.user,
                updated_by=request.user,
            )
            for issue in issues
        ],
        batch_size=10,
        ignore_conflicts=True,
    )

    issue_activity.delay(
        type="issue_relation.activity.created",
        requested_data=json.dumps({"relation_type": relation_type, "issues": issues}, cls=DjangoJSONEncoder),
        actor_id=str(request.user.id),
        issue_id=str(issue_id),
        project_id=str(project_id),
        current_instance=None,
        epoch=int(timezone.now().timestamp()),
        notification=True,
        origin=base_host(request=request, is_app=True),
    )

    if is_reverse:
        refetch_filter = Q(
            issue_id__in=issues,
            related_issue_id=issue_id,
            relation_type=actual_relation,
        )
    else:
        refetch_filter = Q(
            issue_id=issue_id,
            related_issue_id__in=issues,
            relation_type=actual_relation,
        )

    refetched_relations = IssueRelation.objects.filter(
        refetch_filter,
        workspace__slug=slug,
    )
    return refetched_relations, is_reverse


def _delete_issue_relation(request, slug, project_id, issue_id, related_issue_id, allowed_db_types):
    Issue.issue_objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
    # Same visibility rule as creation, so deleting cannot probe relations to work
    # items the caller cannot see.
    if not Issue.objects.filter(visible_issue_q(request.user), workspace__slug=slug, pk=related_issue_id).exists():
        return Response({"error": "Issue relation not found"}, status=status.HTTP_404_NOT_FOUND)

    # Both orientations of the pair can exist (the unique constraint is per ordered
    # pair), so every matching row is removed, not just the first.
    relations = list(
        IssueRelation.objects.filter(
            workspace__slug=slug,
            relation_type__in=allowed_db_types,
        ).filter(
            Q(issue_id=related_issue_id, related_issue_id=issue_id)
            | Q(issue_id=issue_id, related_issue_id=related_issue_id)
        )
    )
    if not relations:
        return Response({"error": "Issue relation not found"}, status=status.HTTP_404_NOT_FOUND)

    deleted = []
    # All-or-nothing: a failure on one row must not leave the other orientation behind.
    with transaction.atomic():
        for relation in relations:
            perspective_relation_type = (
                relation.relation_type
                if str(relation.issue_id) == str(issue_id)
                else get_inverse_relation(relation.relation_type)
            )
            current_instance = json.dumps(IssueRelationSerializer(relation).data, cls=DjangoJSONEncoder)
            relation.delete()
            deleted.append((perspective_relation_type, current_instance))

    for perspective_relation_type, current_instance in deleted:
        issue_activity.delay(
            type="issue_relation.activity.deleted",
            requested_data=json.dumps(
                {"related_issue": str(related_issue_id), "relation_type": perspective_relation_type},
                cls=DjangoJSONEncoder,
            ),
            actor_id=str(request.user.id),
            issue_id=str(issue_id),
            project_id=str(project_id),
            current_instance=current_instance,
            epoch=int(timezone.now().timestamp()),
            notification=True,
            origin=base_host(request=request, is_app=True),
        )
    return Response(status=status.HTTP_204_NO_CONTENT)


class WorkItemDependencyListCreateAPIEndpoint(BaseAPIView):
    """Work Item Dependency List and Create Endpoint"""

    serializer_class = IssueRelationSerializer
    model = IssueRelation
    permission_classes = [ProjectEntityPermission]
    use_read_replica = True

    @work_item_relation_docs(
        operation_id="list_work_item_dependencies",
        summary="List work item dependencies",
        description="Retrieve dependency relations for a work item grouped by blocking, blocked_by, start_before, start_after, finish_before, and finish_after.",  # noqa: E501
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(description="Work item dependencies grouped by relation type"),
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, issue_id):
        """List work item dependencies"""
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        response_data = group_issue_relations(
            slug=slug,
            issue_id=issue_id,
            groups=DEPENDENCY_GROUPS,
            extra_issue_filter=visible_issue_q(request.user),
            fields=PUBLIC_RELATION_FIELDS,
        )
        return Response(response_data, status=status.HTTP_200_OK)

    @work_item_relation_docs(
        operation_id="create_work_item_dependency",
        summary="Create work item dependency",
        description="Create one or more dependency relations for a work item.",
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        request=OpenApiRequest(request=WorkItemDependencyCreateSerializer),
        responses={
            201: OpenApiResponse(description="Work item dependencies created successfully"),
            400: INVALID_REQUEST_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def post(self, request, slug, project_id, issue_id):
        """Create work item dependency"""
        serializer = WorkItemDependencyCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        relation_type = serializer.validated_data["relation_type"]
        refetched_relations, is_reverse = _create_issue_relations(
            request=request,
            slug=slug,
            project_id=project_id,
            issue_id=issue_id,
            relation_type=relation_type,
            target_issue_ids=serializer.validated_data["work_item_ids"],
        )
        related_ids = refetched_relations.values_list(
            "issue_id" if is_reverse else "related_issue_id",
            flat=True,
        )
        items = list(
            build_related_work_items_queryset(slug, extra_issue_filter=visible_issue_q(request.user))
            .filter(pk__in=related_ids)
            .annotate(relation_type=Value(relation_type, output_field=CharField()))
            .values(*PUBLIC_RELATION_FIELDS)
        )
        return Response(items, status=status.HTTP_201_CREATED)


class WorkItemDependencyDetailAPIEndpoint(BaseAPIView):
    """Work Item Dependency Delete Endpoint"""

    model = IssueRelation
    permission_classes = [ProjectEntityPermission]

    @work_item_relation_docs(
        operation_id="delete_work_item_dependency",
        summary="Delete work item dependency",
        description="Remove a dependency relation between a work item and a related work item.",
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        responses={
            204: DELETED_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def delete(self, request, slug, project_id, issue_id, related_issue_id):
        """Delete work item dependency"""
        return _delete_issue_relation(
            request=request,
            slug=slug,
            project_id=project_id,
            issue_id=issue_id,
            related_issue_id=related_issue_id,
            allowed_db_types=DEPENDENCY_DB_TYPES,
        )


class WorkItemCustomRelationListAPIEndpoint(BaseAPIView):
    """Work Item Non-Dependency Relation List Endpoint"""

    model = IssueRelation
    permission_classes = [ProjectEntityPermission]
    use_read_replica = True

    @work_item_relation_docs(
        operation_id="list_work_item_custom_relations",
        summary="List work item non-dependency relations",
        description="Retrieve non-dependency relations (relates_to, duplicate, implemented_by, implements) for a work item.",  # noqa: E501
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(description="Work item non-dependency relations grouped by label"),
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id, issue_id):
        """List work item non-dependency relations"""
        issue = Issue.objects.get(workspace__slug=slug, project_id=project_id, pk=issue_id)
        if guest_cannot_view_issue(request.user.id, issue, slug):
            raise Issue.DoesNotExist()

        response_data = group_issue_relations(
            slug=slug,
            issue_id=issue_id,
            groups=CUSTOM_RELATION_GROUPS,
            extra_issue_filter=visible_issue_q(request.user),
            fields=PUBLIC_RELATION_FIELDS,
        )
        return Response(response_data, status=status.HTTP_200_OK)


class WorkItemCustomRelationDetailAPIEndpoint(BaseAPIView):
    """Work Item Non-Dependency Relation Delete Endpoint"""

    model = IssueRelation
    permission_classes = [ProjectEntityPermission]

    @work_item_relation_docs(
        operation_id="delete_work_item_custom_relation",
        summary="Delete work item non-dependency relation",
        description="Remove a non-dependency relation between a work item and a related work item.",
        parameters=[
            ISSUE_ID_PARAMETER,
        ],
        responses={
            204: DELETED_RESPONSE,
            404: ISSUE_NOT_FOUND_RESPONSE,
        },
    )
    def delete(self, request, slug, project_id, issue_id, related_issue_id):
        """Delete work item non-dependency relation"""
        return _delete_issue_relation(
            request=request,
            slug=slug,
            project_id=project_id,
            issue_id=issue_id,
            related_issue_id=related_issue_id,
            allowed_db_types=CUSTOM_RELATION_DB_TYPES,
        )


class WorkItemRelationDefinitionListAPIEndpoint(BaseAPIView):
    """Workspace Work Item Relation Definition List Endpoint"""

    permission_classes = [WorkspaceUserPermission]
    use_read_replica = True

    @extend_schema(
        operation_id="list_work_item_relation_definitions",
        summary="List work item relation definitions",
        description="Return a paginated list of custom work item relation definitions in the workspace.",
        tags=["Work Item Relations"],
        parameters=[
            WORKSPACE_SLUG_PARAMETER,
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
        ],
        responses={
            200: OpenApiResponse(description="Paginated list of work item relation definitions"),
            401: UNAUTHORIZED_RESPONSE,
            403: FORBIDDEN_RESPONSE,
        },
    )
    def get(self, request, slug):
        """List work item relation definitions"""
        return self.paginate(
            request=request,
            queryset=IssueRelation.objects.none(),
            on_results=lambda rows: [],
        )


class IssueArchiveUnarchiveAPIEndpoint(BaseAPIView):
    """Work Item Archive, Unarchive and Archived List Endpoint"""

    model = Issue
    serializer_class = IssueSerializer
    permission_classes = [ProjectEntityPermission]
    use_read_replica = True

    def get_queryset(self):
        return (
            Issue.objects.annotate(
                sub_issues_count=Issue.issue_objects.filter(parent=OuterRef("id"))
                .order_by()
                .annotate(count=Func(F("id"), function="Count"))
                .values("count")
            )
            .filter(
                project_id=self.kwargs.get("project_id"),
                workspace__slug=self.kwargs.get("slug"),
                archived_at__isnull=False,
            )
            .select_related("project", "workspace", "state", "parent")
            .prefetch_related("assignees", "labels")
            .order_by(self.kwargs.get("order_by", "-created_at"))
            .distinct()
        )

    @work_item_docs(
        operation_id="list_archived_work_items",
        summary="List archived work items",
        description="Retrieve a paginated list of archived work items in a project.",
        parameters=[
            CURSOR_PARAMETER,
            PER_PAGE_PARAMETER,
            EXTERNAL_ID_PARAMETER,
            EXTERNAL_SOURCE_PARAMETER,
            ORDER_BY_PARAMETER,
            FIELDS_PARAMETER,
            EXPAND_PARAMETER,
            PQL_PARAMETER,
        ],
        responses={
            200: create_paginated_response(
                IssueSerializer,
                "PaginatedArchivedWorkItemResponse",
                "Paginated list of archived work items",
                "Paginated Archived Work Items",
            ),
            400: INVALID_REQUEST_RESPONSE,
            404: PROJECT_NOT_FOUND_RESPONSE,
        },
    )
    def get(self, request, slug, project_id):
        """List archived work items"""
        unsupported_filters = [param for param in ("filters",) if request.GET.get(param)]
        if unsupported_filters:
            return _unsupported_filter_response(unsupported_filters)

        external_id = request.GET.get("external_id")
        external_source = request.GET.get("external_source")

        if external_id and external_source:
            lookup = Issue.objects.filter(
                external_id=external_id,
                external_source=external_source,
                workspace__slug=slug,
                project_id=project_id,
                archived_at__isnull=False,
            )
            lookup = apply_pql(lookup, request, slug, project_id)
            if isinstance(lookup, Response):
                return lookup
            issue = lookup.get()
            if guest_cannot_view_issue(request.user.id, issue, slug):
                raise Issue.DoesNotExist()
            return Response(
                IssueSerializer(issue, fields=self.fields, expand=self.expand).data,
                status=status.HTTP_200_OK,
            )

        restricted_guest = is_restricted_guest(request.user.id, project_id, slug)
        order_by_param = sanitize_order_by(
            request.GET.get("order_by", "-created_at"),
            ISSUE_ORDER_BY_ALLOWLIST,
            default="-created_at",
        )

        issue_queryset = (
            self.get_queryset()
            .annotate(
                cycle_id=Subquery(
                    CycleIssue.objects.filter(issue=OuterRef("id"), deleted_at__isnull=True).values("cycle_id")[:1]
                )
            )
            .annotate(
                link_count=IssueLink.objects.filter(issue=OuterRef("id"))
                .order_by()
                .annotate(count=Func(F("id"), function="Count"))
                .values("count")
            )
            .annotate(
                attachment_count=FileAsset.objects.filter(
                    issue_id=OuterRef("id"),
                    entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
                )
                .order_by()
                .annotate(count=Func(F("id"), function="Count"))
                .values("count")
            )
        )

        total_issue_queryset = Issue.objects.filter(
            project_id=project_id,
            workspace__slug=slug,
            archived_at__isnull=False,
        )

        if restricted_guest:
            issue_queryset = issue_queryset.filter(created_by=request.user)
            total_issue_queryset = total_issue_queryset.filter(created_by=request.user)

        issue_queryset = apply_pql(issue_queryset, request, slug, project_id)
        if isinstance(issue_queryset, Response):
            return issue_queryset
        total_issue_queryset = apply_pql(total_issue_queryset, request, slug, project_id)
        if isinstance(total_issue_queryset, Response):
            return total_issue_queryset

        issue_queryset = _apply_public_issue_ordering(issue_queryset, order_by_param)

        return self.paginate(
            request=request,
            queryset=issue_queryset,
            total_count_queryset=total_issue_queryset,
            on_results=lambda issues: IssueSerializer(issues, many=True, fields=self.fields, expand=self.expand).data,
        )

    @work_item_docs(
        operation_id="archive_work_item",
        summary="Archive work item",
        description="Archive a completed or cancelled work item.",
        request={},
        responses={
            200: ARCHIVED_RESPONSE,
            400: CANNOT_ARCHIVE_RESPONSE,
            404: WORK_ITEM_NOT_FOUND_RESPONSE,
        },
    )
    def post(self, request, slug, project_id, pk):
        """Archive work item"""
        # The lock keeps the state-group check valid until archived_at is written, and
        # update_fields keeps a concurrent edit from being overwritten with stale values.
        # updated_at is listed because auto_now fields are skipped when absent from update_fields,
        # and incremental sync filters on it.
        with transaction.atomic():
            issue = (
                Issue.issue_objects.select_related("state")
                .select_for_update(of=("self",))
                .get(
                    workspace__slug=slug,
                    project_id=project_id,
                    pk=pk,
                )
            )
            if not issue.state or issue.state.group not in ["completed", "cancelled"]:
                return Response(
                    {"error": "Can only archive completed or cancelled state group issue"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            archived_at = timezone.now().date()
            current_instance = json.dumps(IssueSerializer(issue).data, cls=DjangoJSONEncoder)
            issue.archived_at = archived_at
            issue.save(update_fields=["archived_at", "updated_at"])
        issue_activity.delay(
            type="issue.activity.updated",
            requested_data=json.dumps({"archived_at": str(archived_at), "automation": False}),
            actor_id=str(request.user.id),
            issue_id=str(issue.id),
            project_id=str(project_id),
            current_instance=current_instance,
            epoch=int(timezone.now().timestamp()),
            notification=True,
            origin=base_host(request=request, is_app=True),
        )
        return Response({"archived_at": str(issue.archived_at)}, status=status.HTTP_200_OK)

    @work_item_docs(
        operation_id="unarchive_work_item",
        summary="Unarchive work item",
        description="Restore an archived work item to active status.",
        request={},
        responses={
            204: UNARCHIVED_RESPONSE,
            404: WORK_ITEM_NOT_FOUND_RESPONSE,
        },
    )
    def delete(self, request, slug, project_id, pk):
        """Unarchive work item"""
        with transaction.atomic():
            issue = Issue.objects.select_for_update(of=("self",)).get(
                workspace__slug=slug,
                project_id=project_id,
                archived_at__isnull=False,
                pk=pk,
            )
            current_instance = json.dumps(IssueSerializer(issue).data, cls=DjangoJSONEncoder)
            issue.archived_at = None
            issue.save(update_fields=["archived_at", "updated_at"])
        issue_activity.delay(
            type="issue.activity.updated",
            requested_data=json.dumps({"archived_at": None}),
            actor_id=str(request.user.id),
            issue_id=str(issue.id),
            project_id=str(project_id),
            current_instance=current_instance,
            epoch=int(timezone.now().timestamp()),
            notification=True,
            origin=base_host(request=request, is_app=True),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


_COUNT_M2M_RELATIONS = {
    "labels__id": (
        "active_label_issue",
        FilteredRelation("label_issue", condition=Q(label_issue__deleted_at__isnull=True)),
        "active_label_issue__label_id",
    ),
    "assignees__id": (
        "active_issue_assignee",
        FilteredRelation("issue_assignee", condition=Q(issue_assignee__deleted_at__isnull=True)),
        "active_issue_assignee__assignee_id",
    ),
    "issue_module__module_id": (
        "active_issue_module",
        FilteredRelation("issue_module", condition=Q(issue_module__deleted_at__isnull=True)),
        "active_issue_module__module_id",
    ),
}


def _prepare_count_group_field(queryset, field_name):
    if field_name in _COUNT_M2M_RELATIONS:
        alias, relation, orm_field = _COUNT_M2M_RELATIONS[field_name]
        return queryset.annotate(**{alias: relation}), orm_field
    if field_name == "cycle_id":
        return (
            queryset.annotate(
                cycle_id=Subquery(
                    CycleIssue.objects.filter(issue=OuterRef("id"), deleted_at__isnull=True).values("cycle_id")[:1]
                )
            ),
            "cycle_id",
        )
    return queryset, field_name


class IssueCountEndpoint(BaseAPIView):
    """Workspace Work Item Count Endpoint"""

    permission_classes = [WorkspaceUserPermission]
    use_read_replica = True

    @extend_schema(
        operation_id="count_work_items",
        summary="Count work items",
        description="Return the count of visible work items across the workspace with optional grouping.",
        tags=["Work Items"],
        parameters=[
            WORKSPACE_SLUG_PARAMETER,
            OpenApiParameter(
                name="pql",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Plane Query Language (PQL) expression to filter the counted work items.",
            ),
            OpenApiParameter(
                name="group_by",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Field used to group the counts.",
            ),
            OpenApiParameter(
                name="sub_group_by",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Field used to sub-group the counts. Requires group_by.",
            ),
        ],
        responses={
            200: OpenApiResponse(description="Work item count results"),
            400: INVALID_REQUEST_RESPONSE,
            401: UNAUTHORIZED_RESPONSE,
            403: FORBIDDEN_RESPONSE,
        },
    )
    def get(self, request, slug):
        """Count work items across a workspace"""
        if request.GET.get("filters"):
            return _unsupported_filter_response(["filters"])

        group_by = request.GET.get("group_by") or None
        sub_group_by = request.GET.get("sub_group_by") or None

        if sub_group_by and not group_by:
            return Response(
                {"error": "sub_group_by can only be used when group_by is also provided"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if group_by and group_by not in ISSUE_GROUP_BY_ALLOWLIST:
            return Response(
                {"error": f"Invalid group_by field: {group_by}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if sub_group_by and sub_group_by not in ISSUE_GROUP_BY_ALLOWLIST:
            return Response(
                {"error": f"Invalid sub_group_by field: {sub_group_by}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if group_by and sub_group_by and group_by == sub_group_by:
            return Response(
                {"error": "Group by and sub group by cannot have same parameters"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        visible_issue_subquery = (
            Issue.issue_objects.filter(id=OuterRef("id")).filter(visible_issue_q(request.user)).values("id")
        )
        issues = Issue.issue_objects.filter(
            project__archived_at__isnull=True,
            workspace__slug=slug,
        ).filter(Exists(visible_issue_subquery))

        issues = apply_pql(issues, request, slug)
        if isinstance(issues, Response):
            return issues

        total_count = issues.values("id").distinct().count()
        grouped_counts = {}

        if group_by:
            grouped_qs, group_orm_field = _prepare_count_group_field(issues, group_by)
            group_rows = grouped_qs.order_by().values(group_orm_field).annotate(count=Count("id", distinct=True))

            if sub_group_by:
                sub_grouped_qs, sub_group_orm_field = _prepare_count_group_field(grouped_qs, sub_group_by)
                sub_rows = (
                    sub_grouped_qs.order_by()
                    .values(group_orm_field, sub_group_orm_field)
                    .annotate(count=Count("id", distinct=True))
                )
                for row in group_rows:
                    g_key = "None" if row[group_orm_field] is None else str(row[group_orm_field])
                    grouped_counts[g_key] = {
                        "count": row["count"],
                        "sub_grouped_counts": {},
                    }
                for row in sub_rows:
                    g_key = "None" if row[group_orm_field] is None else str(row[group_orm_field])
                    sg_key = "None" if row[sub_group_orm_field] is None else str(row[sub_group_orm_field])
                    if g_key not in grouped_counts:
                        grouped_counts[g_key] = {"count": 0, "sub_grouped_counts": {}}
                    grouped_counts[g_key]["sub_grouped_counts"][sg_key] = {"count": row["count"]}
            else:
                for row in group_rows:
                    g_key = "None" if row[group_orm_field] is None else str(row[group_orm_field])
                    grouped_counts[g_key] = {"count": row["count"]}

        return Response(
            {
                "grouped_by": group_by,
                "sub_grouped_by": sub_group_by,
                "total_count": total_count,
                "grouped_counts": grouped_counts,
            },
            status=status.HTTP_200_OK,
        )
