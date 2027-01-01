# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from itertools import chain

# Django imports
from django.db.models import Prefetch, Q, prefetch_related_objects
from django.utils.decorators import method_decorator
from django.views.decorators.gzip import gzip_page

# Third Party imports
from rest_framework.response import Response
from rest_framework import status

# Module imports
from .. import BaseAPIView
from .relation import issue_in_project
from plane.app.serializers import IssueActivitySerializer, IssueCommentSerializer
from plane.app.permissions import ProjectEntityPermission, allow_permission, issue_hidden_from_guest, ROLE
from plane.db.models import IssueActivity, IssueComment, CommentReaction, IntakeIssue


def _prefetch_history_assets(rows):
    # Skip empty lookups when the history uses plain URLs or has no images.
    prefetch_related_objects([row.actor for row in rows if row.actor and row.actor.avatar_asset_id], "avatar_asset")
    prefetch_related_objects([row.project for row in rows if row.project.cover_image_asset_id], "cover_image_asset")
    prefetch_related_objects([row.workspace for row in rows if row.workspace.logo_asset_id], "logo_asset")


class IssueActivityEndpoint(BaseAPIView):
    permission_classes = [ProjectEntityPermission]
    use_read_replica = True

    @method_decorator(gzip_page)
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        filters = {}
        if request.GET.get("created_at__gt", None) is not None:
            filters = {"created_at__gt": request.GET.get("created_at__gt")}

        # The issue must belong to the URL workspace + project; the activity and comment
        # rows below are keyed by it. Archived and intake issues keep their history.
        if not issue_in_project(issue_id, slug, project_id, include_archived=True):
            return Response({"error": "Issue not found"}, status=status.HTTP_404_NOT_FOUND)
        # A restricted guest may only see the activity/comments of issues they
        # created, mirroring the issue-detail visibility rule.
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )

        issue_activities = (
            IssueActivity.objects.filter(issue_id=issue_id)
            .filter(
                ~Q(field__in=["comment", "vote", "reaction", "draft"]),
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
                project__archived_at__isnull=True,
                workspace__slug=slug,
                project_id=project_id,
            )
            .filter(**filters)
            .select_related("actor", "workspace", "issue", "project")
        ).order_by("created_at")
        issue_comments = (
            IssueComment.objects.filter(issue_id=issue_id)
            .filter(
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
                project__archived_at__isnull=True,
                workspace__slug=slug,
                project_id=project_id,
            )
            .filter(**filters)
            .order_by("created_at")
            .select_related("actor", "issue", "project", "workspace")
            .prefetch_related(
                Prefetch(
                    "comment_reactions",
                    queryset=CommentReaction.objects.select_related("actor"),
                )
            )
        )

        if request.GET.get("activity_type", None) == "issue-property":
            issue_activities = issue_activities.prefetch_related(
                Prefetch(
                    "issue__issue_intake",
                    queryset=IntakeIssue.objects.only("source_email", "source", "extra"),
                    to_attr="source_data",
                )
            )
            _prefetch_history_assets(issue_activities)
            issue_activities = IssueActivitySerializer(issue_activities, many=True).data
            return Response(issue_activities, status=status.HTTP_200_OK)

        if request.GET.get("activity_type", None) == "issue-comment":
            _prefetch_history_assets(issue_comments)
            issue_comments = IssueCommentSerializer(issue_comments, many=True).data
            return Response(issue_comments, status=status.HTTP_200_OK)

        _prefetch_history_assets([*issue_activities, *issue_comments])
        result_list = sorted(
            chain(
                IssueActivitySerializer(issue_activities, many=True).data,
                IssueCommentSerializer(issue_comments, many=True).data,
            ),
            key=lambda instance: instance["created_at"],
        )

        return Response(result_list, status=status.HTTP_200_OK)
