# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json

# Django imports
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.db.models import Max, Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.work_item_template import WorkItemTemplateSerializer
from plane.app.views.base import BaseAPIView
from plane.bgtasks.issue_activities_task import issue_activity
from plane.bgtasks.issue_description_version_task import issue_description_version_task
from plane.bgtasks.webhook_task import model_activity
from plane.db.models import (
    IssueAssignee,
    ProjectMember,
    TemplateApplicationItem,
    WorkItemTemplate,
    WorkItemTemplateStep,
    Workspace,
    WorkspaceMember,
)
from plane.utils.host import base_host
from plane.utils.uuid import is_valid_uuid
from plane.utils.work_item_templates import (
    build_plan,
    can_create_in_project,
    create_from_plan,
    parse_date,
    product_of,
    target_project,
)

# Guests do not see templates.
READERS = [ROLE.ADMIN, ROLE.MEMBER]


def _is_uuid(value):
    return bool(value) and is_valid_uuid(str(value))


def bad_request(error):
    return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)


def is_workspace_admin(user, slug):
    return WorkspaceMember.objects.filter(
        workspace__slug=slug, member=user, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def templates_of(workspace):
    steps = WorkItemTemplateStep.objects.order_by("sort_order", "created_at")
    return WorkItemTemplate.objects.filter(workspace=workspace).prefetch_related(Prefetch("steps", queryset=steps))


class WorkItemTemplateBaseView(BaseAPIView):
    use_read_replica = False

    def handle_exception(self, exc):
        if isinstance(exc, IntegrityError):
            return bad_request("NAME_ALREADY_EXISTS")
        return super().handle_exception(exc)

    def context(self, request, slug, workspace):
        return {
            "workspace_id": workspace.id,
            "user": request.user,
            "is_workspace_admin": is_workspace_admin(request.user, slug),
        }


class WorkItemTemplateListEndpoint(WorkItemTemplateBaseView):
    @allow_permission(READERS, level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        templates = templates_of(workspace)
        if request.GET.get("is_active") == "true":
            templates = templates.filter(is_active=True)
        if request.GET.get("mine") == "true":
            templates = templates.filter(created_by=request.user)
        serializer = WorkItemTemplateSerializer(templates, many=True, context=self.context(request, slug, workspace))
        return Response(serializer.data, status=status.HTTP_200_OK)

    @allow_permission(READERS, level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        serializer = WorkItemTemplateSerializer(data=request.data, context=self.context(request, slug, workspace))
        serializer.is_valid(raise_exception=True)
        values = {"workspace_id": workspace.id}
        if "sort_order" not in serializer.validated_data:
            last = WorkItemTemplate.objects.filter(workspace=workspace).aggregate(last=Max("sort_order"))["last"] or 0
            values["sort_order"] = last + 10000
        template = serializer.save(**values)
        data = WorkItemTemplateSerializer(
            templates_of(workspace).get(pk=template.pk), context=self.context(request, slug, workspace)
        ).data
        return Response(data, status=status.HTTP_201_CREATED)


class WorkItemTemplateDetailEndpoint(WorkItemTemplateBaseView):
    def editable(self, request, slug, template):
        return template.created_by_id == request.user.id or is_workspace_admin(request.user, slug)

    @allow_permission(READERS, level="WORKSPACE")
    def get(self, request, slug, pk):
        workspace = get_object_or_404(Workspace, slug=slug)
        template = get_object_or_404(templates_of(workspace), pk=pk)
        serializer = WorkItemTemplateSerializer(template, context=self.context(request, slug, workspace))
        return Response(serializer.data, status=status.HTTP_200_OK)

    @allow_permission(READERS, level="WORKSPACE")
    def patch(self, request, slug, pk):
        workspace = get_object_or_404(Workspace, slug=slug)
        template = get_object_or_404(WorkItemTemplate, pk=pk, workspace=workspace)
        if not self.editable(request, slug, template):
            return Response({"error": "Only the author or a workspace admin can change the template."}, status=403)
        serializer = WorkItemTemplateSerializer(
            template, data=request.data, partial=True, context=self.context(request, slug, workspace)
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        data = WorkItemTemplateSerializer(
            templates_of(workspace).get(pk=pk), context=self.context(request, slug, workspace)
        ).data
        return Response(data, status=status.HTTP_200_OK)

    @allow_permission(READERS, level="WORKSPACE")
    def delete(self, request, slug, pk):
        template = get_object_or_404(WorkItemTemplate, pk=pk, workspace__slug=slug)
        if not self.editable(request, slug, template):
            return Response({"error": "Only the author or a workspace admin can delete the template."}, status=403)
        # Created tasks and the record of applications stay.
        with transaction.atomic():
            template.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ApplyWorkItemTemplateEndpoint(BaseAPIView):
    """Creates the tasks of a template for a product, or with `preview` only shows them."""

    use_read_replica = False

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        product = product_of(slug, project_id, issue_id)
        if product is None:
            return Response({"error": "Product not found"}, status=status.HTTP_404_NOT_FOUND)
        template = (
            WorkItemTemplate.objects.filter(
                pk=request.data.get("template_id"), workspace_id=product.workspace_id, is_active=True
            )
            .prefetch_related(
                Prefetch("steps", queryset=WorkItemTemplateStep.objects.order_by("sort_order", "created_at"))
            )
            .first()
            if _is_uuid(request.data.get("template_id"))
            else None
        )
        if template is None:
            return bad_request("TEMPLATE_NOT_FOUND")
        project_ref = request.data.get("target_project_id") or template.default_project_id or product.project_id
        project = target_project(product.workspace_id, project_ref) if _is_uuid(project_ref) else None
        if project is None:
            return bad_request("PROJECT_NOT_FOUND")
        if not can_create_in_project(request.user, project):
            return Response({"error": "PROJECT_NOT_WRITABLE"}, status=status.HTTP_403_FORBIDDEN)

        start = parse_date(request.data.get("start_date"), "start_date") or timezone.localdate()
        overrides = {}
        changes = request.data.get("steps") or []
        if not isinstance(changes, list):
            return bad_request("STEPS_NOT_A_LIST")
        for change in changes:
            # bool is an int in Python, so the type is compared exactly.
            if not isinstance(change, dict) or type(change.get("index")) is not int:
                return bad_request("STEP_INDEX_REQUIRED")
            overrides[change["index"]] = change
        plan = build_plan(template, product, project, start, overrides)
        if request.data.get("preview"):
            return Response(
                {"template_id": str(template.id), "project_id": str(project.id), **plan}, status=status.HTTP_200_OK
            )

        application, tasks = create_from_plan(template, product, project, plan, request.user)
        self.track(request, slug, product, project, tasks, template.link_sequence)
        return Response(
            {
                "application_id": str(application.id),
                "project_id": str(project.id),
                "issues": [
                    {
                        "id": str(task.id),
                        "name": task.name,
                        "sequence_id": task.sequence_id,
                        "start_date": task.start_date,
                        "target_date": task.target_date,
                    }
                    for task, _ in tasks
                ],
            },
            status=status.HTTP_201_CREATED,
        )

    def track(self, request, slug, product, project, tasks, link_sequence):
        """History, notifications, webhooks and description versions, as when a task is created by hand."""
        common = {
            "actor_id": str(request.user.id),
            "current_instance": None,
            "epoch": int(timezone.now().timestamp()),
            "notification": True,
            "origin": base_host(request=request, is_app=True),
        }
        for task, data in tasks:
            issue_activity.delay(
                type="issue.activity.created",
                requested_data=json.dumps(data, cls=DjangoJSONEncoder),
                issue_id=str(task.id),
                project_id=str(project.id),
                **common,
            )
            model_activity.delay(
                model_name="issue",
                model_id=str(task.id),
                requested_data=data,
                current_instance=None,
                actor_id=request.user.id,
                slug=slug,
                origin=common["origin"],
            )
            issue_description_version_task.delay(
                updated_issue=json.dumps(data, cls=DjangoJSONEncoder),
                issue_id=str(task.id),
                user_id=request.user.id,
                is_creating=True,
            )
        if project.id != product.project_id:
            issue_activity.delay(
                type="issue_relation.activity.created",
                requested_data=json.dumps(
                    {"issues": [str(task.id) for task, _ in tasks], "relation_type": "relates_to"}
                ),
                issue_id=str(product.id),
                project_id=str(product.project_id),
                **common,
            )
        if link_sequence:
            for (earlier, _), (later, _) in zip(tasks, tasks[1:]):
                issue_activity.delay(
                    type="issue_relation.activity.created",
                    requested_data=json.dumps({"issues": [str(earlier.id)], "relation_type": "blocked_by"}),
                    issue_id=str(later.id),
                    project_id=str(project.id),
                    **common,
                )


class ProductTemplateTaskListEndpoint(BaseAPIView):
    """Tasks that templates created for a product, in the projects the reader belongs to."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        product = product_of(slug, project_id, issue_id)
        if product is None:
            return Response({"error": "Product not found"}, status=status.HTTP_404_NOT_FOUND)
        readable = ProjectMember.objects.filter(
            member=request.user, workspace_id=product.workspace_id, is_active=True
        ).values("project_id")
        items = (
            TemplateApplicationItem.objects.filter(
                application__product=product,
                issue__deleted_at__isnull=True,
                issue__archived_at__isnull=True,
                issue__project_id__in=readable,
            )
            .select_related("application", "issue", "issue__state", "issue__project")
            .prefetch_related(
                Prefetch(
                    "issue__issue_assignee",
                    queryset=IssueAssignee.objects.filter(assignee__is_active=True),
                    to_attr="active_assignees",
                )
            )
            .order_by("-application__created_at", "step_index")
        )
        data = [
            {
                "id": str(item.issue_id),
                "name": item.issue.name,
                "sequence_id": item.issue.sequence_id,
                "project_id": str(item.issue.project_id),
                "project_identifier": item.issue.project.identifier,
                "project_name": item.issue.project.name,
                "state": (
                    {
                        "id": str(item.issue.state_id),
                        "name": item.issue.state.name,
                        "group": item.issue.state.group,
                        "color": item.issue.state.color,
                    }
                    if item.issue.state_id
                    else None
                ),
                "assignee_ids": [str(row.assignee_id) for row in item.issue.active_assignees],
                "start_date": item.issue.start_date,
                "target_date": item.issue.target_date,
                "application_id": str(item.application_id),
                "template_name": item.application.template_name,
                "same_project": item.issue.project_id == product.project_id,
            }
            for item in items
        ]
        return Response(data, status=status.HTTP_200_OK)
