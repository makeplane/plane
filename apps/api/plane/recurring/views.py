from datetime import datetime, time

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from plane.app.views.base import BaseAPIView
from plane.rbac.permissions import get_workspace_for_slug, has_permission, require_permission
from plane.recurring.models import TodoItem, TodoPeriod, TodoTemplate
from plane.recurring.serializers import TodoItemSerializer, TodoPeriodSerializer, TodoTemplateSerializer
from plane.recurring.services import generate_due_todos, recalculate_period_status


def _parse_date(value, field_name):
    if not value:
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise ValueError(f"Invalid {field_name}; expected YYYY-MM-DD.")
    return parsed


class TodoTemplateListCreateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("recurring.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        qs = TodoTemplate.objects.filter(workspace=workspace).prefetch_related(
            "items", "assignees", "assignee_role", "assignee_team"
        )
        cadence = request.query_params.get("cadence")
        if cadence:
            qs = qs.filter(cadence=cadence)
        is_active = request.query_params.get("is_active")
        if is_active is not None:
            qs = qs.filter(is_active=is_active.lower() in ("1", "true", "yes"))
        return Response(TodoTemplateSerializer(qs, many=True).data, status=status.HTTP_200_OK)

    @require_permission("recurring.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        serializer = TodoTemplateSerializer(data=request.data, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                template = serializer.save()
            except IntegrityError:
                return Response(
                    {"error": "A todo template with this name already exists."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(TodoTemplateSerializer(template).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class TodoTemplateDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def _get_template(self, workspace, pk):
        return (
            TodoTemplate.objects.filter(workspace=workspace, pk=pk)
            .prefetch_related("items", "assignees", "assignee_role", "assignee_team")
            .first()
        )

    @require_permission("recurring.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        template = self._get_template(workspace, pk)
        if template is None:
            return Response({"error": "Todo template not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(TodoTemplateSerializer(template).data, status=status.HTTP_200_OK)

    @require_permission("recurring.manage")
    def patch(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        template = self._get_template(workspace, pk)
        if template is None:
            return Response({"error": "Todo template not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = TodoTemplateSerializer(
            template, data=request.data, partial=True, context={"workspace": workspace}
        )
        if serializer.is_valid():
            try:
                template = serializer.save()
            except IntegrityError:
                return Response(
                    {"error": "A todo template with this name already exists."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(TodoTemplateSerializer(template).data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @require_permission("recurring.manage")
    def delete(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        template = TodoTemplate.objects.filter(workspace=workspace, pk=pk).first()
        if template is None:
            return Response({"error": "Todo template not found."}, status=status.HTTP_404_NOT_FOUND)
        TodoTemplate.objects.filter(pk=template.pk).update(deleted_at=timezone.now(), is_active=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecurringGenerateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("recurring.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        result = generate_due_todos(workspace=workspace)
        return Response(result, status=status.HTTP_200_OK)


class TodoPeriodListEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("recurring.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        qs = TodoPeriod.objects.filter(workspace=workspace).select_related(
            "template", "assignee", "project"
        ).prefetch_related("items", "items__completed_by")

        can_view_all = has_permission(request.user, workspace, "recurring.view_all") or has_permission(
            request.user, workspace, "recurring.manage"
        )
        assignee_id = request.query_params.get("assignee_id")
        if not can_view_all:
            assignee_id = str(request.user.id)
        if assignee_id:
            qs = qs.filter(assignee_id=assignee_id)

        cadence = request.query_params.get("cadence")
        if cadence:
            qs = qs.filter(cadence=cadence)
        period_status = request.query_params.get("status")
        if period_status:
            qs = qs.filter(status=period_status)
        template_id = request.query_params.get("template_id")
        if template_id:
            qs = qs.filter(template_id=template_id)
        try:
            start_from = _parse_date(request.query_params.get("from"), "from")
            start_to = _parse_date(request.query_params.get("to"), "to")
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if start_from:
            qs = qs.filter(period_end__gte=start_from)
        if start_to:
            qs = qs.filter(period_start__lte=start_to)

        return Response(TodoPeriodSerializer(qs, many=True).data, status=status.HTTP_200_OK)


class TodoPeriodDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("recurring.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        period = (
            TodoPeriod.objects.filter(workspace=workspace, pk=pk)
            .select_related("template", "assignee", "project")
            .prefetch_related("items", "items__completed_by")
            .first()
        )
        if period is None:
            return Response({"error": "Todo period not found."}, status=status.HTTP_404_NOT_FOUND)
        can_view_all = has_permission(request.user, workspace, "recurring.view_all") or has_permission(
            request.user, workspace, "recurring.manage"
        )
        if not can_view_all and period.assignee_id != request.user.id:
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        return Response(TodoPeriodSerializer(period).data, status=status.HTTP_200_OK)


class TodoItemUpdateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("recurring.complete")
    def patch(self, request, slug, pk, item_pk):
        workspace = get_workspace_for_slug(slug)
        period = TodoPeriod.objects.filter(workspace=workspace, pk=pk).first()
        if period is None:
            return Response({"error": "Todo period not found."}, status=status.HTTP_404_NOT_FOUND)
        item = TodoItem.objects.filter(period=period, pk=item_pk).first()
        if item is None:
            return Response({"error": "Todo item not found."}, status=status.HTTP_404_NOT_FOUND)

        can_manage = has_permission(request.user, workspace, "recurring.manage")
        if period.assignee_id != request.user.id and not can_manage:
            return Response({"error": "You can only update your own assigned todos."}, status=status.HTTP_403_FORBIDDEN)

        if "is_completed" not in request.data:
            return Response({"error": "is_completed is required."}, status=status.HTTP_400_BAD_REQUEST)
        is_completed = bool(request.data.get("is_completed"))
        item.is_completed = is_completed
        if is_completed:
            item.completed_at = timezone.now()
            item.completed_by = request.user
        else:
            item.completed_at = None
            item.completed_by = None
        if "notes" in request.data:
            item.notes = request.data.get("notes") or ""
        item.save()
        recalculate_period_status(period)
        period.refresh_from_db()
        return Response(
            {
                "item": TodoItemSerializer(item).data,
                "period_status": period.status,
                "progress": TodoPeriodSerializer(period).data["progress"],
            },
            status=status.HTTP_200_OK,
        )


class RecurringSummaryEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("recurring.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        can_view_all = has_permission(request.user, workspace, "recurring.view_all") or has_permission(
            request.user, workspace, "recurring.manage"
        )
        assignee_id = request.query_params.get("assignee_id")
        if not can_view_all:
            assignee_id = str(request.user.id)
        try:
            start_from = _parse_date(request.query_params.get("from"), "from")
            start_to = _parse_date(request.query_params.get("to"), "to")
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        periods_qs = TodoPeriod.objects.filter(workspace=workspace).select_related("assignee")
        if assignee_id:
            periods_qs = periods_qs.filter(assignee_id=assignee_id)
        if start_from:
            periods_qs = periods_qs.filter(period_end__gte=start_from)
        if start_to:
            periods_qs = periods_qs.filter(period_start__lte=start_to)
        cadence = request.query_params.get("cadence")
        if cadence:
            periods_qs = periods_qs.filter(cadence=cadence)

        rows = []
        seen = {}
        for period in periods_qs.prefetch_related("items"):
            key = (str(period.assignee_id), period.cadence)
            if key not in seen:
                seen[key] = {
                    "assignee_id": str(period.assignee_id),
                    "assignee_name": period.assignee.display_name,
                    "assignee_email": period.assignee.email,
                    "cadence": period.cadence,
                    "total_periods": 0,
                    "completed_periods": 0,
                    "total_items": 0,
                    "completed_items": 0,
                }
                rows.append(seen[key])
            item = seen[key]
            item["total_periods"] += 1
            if period.status == "completed":
                item["completed_periods"] += 1
            items = list(period.items.all())
            item["total_items"] += len(items)
            item["completed_items"] += sum(1 for i in items if i.is_completed)

        for row in rows:
            row["item_completion_rate"] = (
                round((row["completed_items"] / row["total_items"]) * 100, 2) if row["total_items"] else 0.0
            )
            row["period_completion_rate"] = (
                round((row["completed_periods"] / row["total_periods"]) * 100, 2) if row["total_periods"] else 0.0
            )

        rows.sort(key=lambda r: (r["assignee_email"], r["cadence"]))
        return Response({"assignee_id": assignee_id, "summary": rows}, status=status.HTTP_200_OK)
