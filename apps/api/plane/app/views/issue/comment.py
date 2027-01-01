# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json

# Django imports
from django.utils import timezone
from django.db.models import Exists
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError

# Third Party imports
from rest_framework.response import Response
from rest_framework import status

# Module imports
from .. import BaseViewSet
from plane.app.serializers import IssueCommentSerializer, CommentReactionSerializer
from plane.app.permissions import allow_permission, issue_hidden_from_guest, ROLE
from plane.db.models import IssueComment, ProjectMember, CommentReaction, Project, Issue
from plane.bgtasks.deletion_task import soft_delete_related_objects
from plane.bgtasks.issue_activities_task import issue_activity
from plane.bgtasks.outbox_task import enqueue_outbox_task, outbox_atomic
from plane.utils.host import base_host
from plane.bgtasks.webhook_task import model_activity, webhook_activity
from .relation import issue_in_project

# Only the content and visibility are client-writable; actor, parent and the
# other relations are set by the server.
COMMENT_WRITABLE_FIELDS = ("comment_html", "comment_json", "access")


class IssueCommentViewSet(BaseViewSet):
    serializer_class = IssueCommentSerializer
    model = IssueComment
    webhook_event = "issue_comment"

    filterset_fields = ["issue__id", "workspace__id"]

    def get_queryset(self):
        return self.filter_queryset(
            super()
            .get_queryset()
            .filter(workspace__slug=self.kwargs.get("slug"))
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(issue_id=self.kwargs.get("issue_id"), issue__project_id=self.kwargs.get("project_id"))
            .filter(
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
                project__archived_at__isnull=True,
            )
            .select_related("project")
            .select_related("workspace")
            .select_related("issue")
            .annotate(
                is_member=Exists(
                    ProjectMember.objects.filter(
                        workspace__slug=self.kwargs.get("slug"),
                        project_id=self.kwargs.get("project_id"),
                        member_id=self.request.user.id,
                        is_active=True,
                    )
                )
            )
            .distinct()
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def list(self, request, slug, project_id, issue_id):
        # Same as the history endpoint: the issue must belong to the URL workspace + project.
        if not issue_in_project(issue_id, slug, project_id, include_archived=True):
            return Response({"error": "Issue not found"}, status=status.HTTP_404_NOT_FOUND)
        # A restricted guest may only see the comments of issues they created,
        # mirroring the issue-detail visibility rule.
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().list(request, slug, project_id, issue_id)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def retrieve(self, request, slug, project_id, issue_id, pk):
        # A restricted guest may only see the comments of issues they created,
        # mirroring the issue-detail visibility rule.
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().retrieve(request, slug, project_id, issue_id, pk)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def create(self, request, slug, project_id, issue_id):
        project = Project.objects.get(pk=project_id)
        # SECURITY: bind the issue to the URL workspace + project. `allow_permission` only
        # checks that the caller is a member of `project_id`, never that `issue_id` lives in
        # it, so a bare pk lookup let any project member comment on an issue in another
        # project/workspace — and read that issue's full `issue_detail` back out of the 201
        # response.
        issue = Issue.objects.filter(pk=issue_id, workspace__slug=slug, project_id=project_id).first()
        if issue is None:
            return Response({"error": "Issue not found"}, status=status.HTTP_404_NOT_FOUND)
        if (
            ProjectMember.objects.filter(
                workspace__slug=slug,
                project_id=project_id,
                member=request.user,
                role=5,
                is_active=True,
            ).exists()
            and not project.guest_view_all_features
            and not issue.created_by == request.user
        ):
            return Response(
                {"error": "You are not allowed to comment on the issue"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        data = {key: request.data[key] for key in COMMENT_WRITABLE_FIELDS if key in request.data}
        serializer = IssueCommentSerializer(data=data)
        if serializer.is_valid():
            with outbox_atomic():
                serializer.save(project_id=project_id, issue_id=issue_id, actor=request.user)
                response_data = serializer.data
                enqueue_outbox_task(
                    issue_activity,
                    type="comment.activity.created",
                    requested_data=json.dumps(response_data, cls=DjangoJSONEncoder),
                    actor_id=str(self.request.user.id),
                    issue_id=str(self.kwargs.get("issue_id")),
                    project_id=str(self.kwargs.get("project_id")),
                    current_instance=None,
                    epoch=int(timezone.now().timestamp()),
                    notification=True,
                    origin=base_host(request=request, is_app=True),
                )
                # Send the model activity
                enqueue_outbox_task(
                    model_activity,
                    model_name="issue_comment",
                    model_id=str(response_data["id"]),
                    requested_data=data,
                    current_instance=None,
                    actor_id=request.user.id,
                    slug=slug,
                    origin=base_host(request=request, is_app=True),
                    workspace_id=str(project.workspace_id),
                )
            return Response(response_data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @allow_permission(allowed_roles=[ROLE.ADMIN], creator=True, model=IssueComment)
    def partial_update(self, request, slug, project_id, issue_id, pk):
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )
        issue_comment = IssueComment.objects.get(
            workspace__slug=slug, project_id=project_id, issue_id=issue_id, issue__project_id=project_id, pk=pk
        )
        data = {key: request.data[key] for key in COMMENT_WRITABLE_FIELDS if key in request.data}
        requested_data = json.dumps(data, cls=DjangoJSONEncoder)
        current_instance = json.dumps(IssueCommentSerializer(issue_comment).data, cls=DjangoJSONEncoder)
        serializer = IssueCommentSerializer(issue_comment, data=data, partial=True)
        if serializer.is_valid():
            with outbox_atomic():
                if "comment_html" in data and data["comment_html"] != issue_comment.comment_html:
                    serializer.save(edited_at=timezone.now())
                else:
                    serializer.save()
                response_data = serializer.data
                enqueue_outbox_task(
                    issue_activity,
                    type="comment.activity.updated",
                    requested_data=requested_data,
                    actor_id=str(request.user.id),
                    issue_id=str(issue_id),
                    project_id=str(project_id),
                    current_instance=current_instance,
                    epoch=int(timezone.now().timestamp()),
                    notification=True,
                    origin=base_host(request=request, is_app=True),
                )
                # Send the model activity
                enqueue_outbox_task(
                    model_activity,
                    model_name="issue_comment",
                    model_id=str(pk),
                    requested_data=data,
                    current_instance=current_instance,
                    actor_id=request.user.id,
                    slug=slug,
                    origin=base_host(request=request, is_app=True),
                    workspace_id=str(issue_comment.workspace_id),
                )
            return Response(response_data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @allow_permission(allowed_roles=[ROLE.ADMIN], creator=True, model=IssueComment)
    def destroy(self, request, slug, project_id, issue_id, pk):
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )
        issue_comment = IssueComment.objects.get(
            workspace__slug=slug, project_id=project_id, issue_id=issue_id, issue__project_id=project_id, pk=pk
        )
        current_instance = json.dumps(IssueCommentSerializer(issue_comment).data, cls=DjangoJSONEncoder)
        with outbox_atomic():
            # Update by primary key so a concurrent delete cannot queue a second webhook.
            deleted_at = timezone.now()
            deleted = IssueComment.objects.filter(pk=issue_comment.pk).update(
                deleted_at=deleted_at, updated_at=deleted_at
            )
            if deleted:
                # QuerySet.update skips SoftDeleteModel.delete(), so queue the same cascade.
                enqueue_outbox_task(
                    soft_delete_related_objects,
                    issue_comment._meta.app_label,
                    issue_comment._meta.model_name,
                    issue_comment.pk,
                )
                enqueue_outbox_task(
                    issue_activity,
                    type="comment.activity.deleted",
                    requested_data=json.dumps({"comment_id": str(pk)}),
                    actor_id=str(request.user.id),
                    issue_id=str(issue_id),
                    project_id=str(project_id),
                    current_instance=current_instance,
                    epoch=int(timezone.now().timestamp()),
                    notification=True,
                    origin=base_host(request=request, is_app=True),
                )
                enqueue_outbox_task(
                    webhook_activity,
                    event="issue_comment",
                    verb="deleted",
                    field=None,
                    old_value=None,
                    new_value=None,
                    actor_id=request.user.id,
                    slug=slug,
                    current_site=base_host(request=request, is_app=True),
                    event_id=pk,
                    old_identifier=None,
                    new_identifier=None,
                    workspace_id=str(issue_comment.workspace_id),
                )
        return Response(status=status.HTTP_204_NO_CONTENT)


class CommentReactionViewSet(BaseViewSet):
    serializer_class = CommentReactionSerializer
    model = CommentReaction

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(workspace__slug=self.kwargs.get("slug"))
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(comment_id=self.kwargs.get("comment_id"))
            .filter(
                project__project_projectmember__member=self.request.user,
                project__project_projectmember__is_active=True,
                project__archived_at__isnull=True,
            )
            .order_by("-created_at")
            .distinct()
        )

    def _comment_issue_hidden_from_guest(self, request, slug, project_id, comment_id):
        # A restricted guest may only see or react to comments on issues they
        # created, mirroring the issue-detail visibility rule. Comment reactions
        # are keyed by comment_id, so resolve the parent issue first.
        issue_id = (
            IssueComment.objects.filter(pk=comment_id, workspace__slug=slug, project_id=project_id)
            .values_list("issue_id", flat=True)
            .first()
        )
        return bool(issue_id) and issue_hidden_from_guest(request, slug, project_id, issue_id)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def list(self, request, slug, project_id, comment_id):
        if self._comment_issue_hidden_from_guest(request, slug, project_id, comment_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().list(request, slug, project_id, comment_id)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def create(self, request, slug, project_id, comment_id):
        if self._comment_issue_hidden_from_guest(request, slug, project_id, comment_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            # The URL comment must belong to the URL workspace + project (404 otherwise).
            IssueComment.objects.get(pk=comment_id, workspace__slug=slug, project_id=project_id)
            serializer = CommentReactionSerializer(data=request.data)
            if serializer.is_valid():
                serializer.save(
                    project_id=project_id,
                    actor_id=request.user.id,
                    comment_id=comment_id,
                )
                issue_activity.delay(
                    type="comment_reaction.activity.created",
                    requested_data=json.dumps(request.data, cls=DjangoJSONEncoder),
                    actor_id=str(request.user.id),
                    issue_id=None,
                    project_id=str(project_id),
                    current_instance=None,
                    epoch=int(timezone.now().timestamp()),
                    notification=True,
                    origin=base_host(request=request, is_app=True),
                )
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except IntegrityError:
            return Response(
                {"error": "Reaction already exists for the user"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def destroy(self, request, slug, project_id, comment_id, reaction_code):
        if self._comment_issue_hidden_from_guest(request, slug, project_id, comment_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )
        comment_reaction = CommentReaction.objects.get(
            workspace__slug=slug,
            project_id=project_id,
            comment_id=comment_id,
            reaction=reaction_code,
            actor=request.user,
        )
        issue_activity.delay(
            type="comment_reaction.activity.deleted",
            requested_data=None,
            actor_id=str(self.request.user.id),
            issue_id=None,
            project_id=str(self.kwargs.get("project_id", None)),
            current_instance=json.dumps(
                {
                    "reaction": str(reaction_code),
                    "identifier": str(comment_reaction.id),
                    "comment_id": str(comment_id),
                }
            ),
            epoch=int(timezone.now().timestamp()),
            notification=True,
            origin=base_host(request=request, is_app=True),
        )
        comment_reaction.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
