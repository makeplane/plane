import csv
from uuid import UUID

from django.db import IntegrityError
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from plane.app.views.base import BaseAPIView
from plane.mee.models import Evaluation, Framework, Indicator, IndicatorTarget, MEPeriod
from plane.mee.serializers import (
    EvaluationSerializer,
    FrameworkSerializer,
    IndicatorSerializer,
    MEPeriodSerializer,
    TargetSerializer,
)
from plane.mee.services import (
    build_evaluation_queryset,
    review_evaluation,
    submit_evaluation,
    summarize_evaluations,
)
from plane.rbac.permissions import get_workspace_for_slug, has_permission, require_permission


def _valid_uuid(value):
    if not value:
        return None
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


class FrameworkListCreateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        qs = Framework.objects.filter(workspace=workspace)
        is_active = request.query_params.get("is_active")
        if is_active is not None:
            qs = qs.filter(is_active=is_active.lower() in ("1", "true", "yes"))
        return Response(FrameworkSerializer(qs, many=True).data, status=status.HTTP_200_OK)

    @require_permission("mee.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        serializer = FrameworkSerializer(data=request.data, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save(workspace=workspace)
            except IntegrityError:
                return Response({"error": "A framework with this name already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class FrameworkDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        framework = Framework.objects.filter(workspace=workspace, pk=pk).first()
        if framework is None:
            return Response({"error": "Framework not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(FrameworkSerializer(framework).data, status=status.HTTP_200_OK)

    @require_permission("mee.manage")
    def patch(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        framework = Framework.objects.filter(workspace=workspace, pk=pk).first()
        if framework is None:
            return Response({"error": "Framework not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = FrameworkSerializer(framework, data=request.data, partial=True, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response({"error": "A framework with this name already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @require_permission("mee.manage")
    def delete(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        framework = Framework.objects.filter(workspace=workspace, pk=pk).first()
        if framework is None:
            return Response({"error": "Framework not found."}, status=status.HTTP_404_NOT_FOUND)
        Framework.objects.filter(pk=framework.pk).update(deleted_at=timezone.now(), is_active=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class IndicatorListCreateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        qs = Indicator.objects.filter(workspace=workspace).select_related("framework")
        framework_id = request.query_params.get("framework_id")
        if framework_id:
            qs = qs.filter(framework_id=framework_id)
        category = request.query_params.get("category")
        if category:
            qs = qs.filter(category=category)
        is_active = request.query_params.get("is_active")
        if is_active is not None:
            qs = qs.filter(is_active=is_active.lower() in ("1", "true", "yes"))
        return Response(IndicatorSerializer(qs, many=True).data, status=status.HTTP_200_OK)

    @require_permission("mee.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        serializer = IndicatorSerializer(data=request.data, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save(workspace=workspace)
            except IntegrityError:
                return Response({"error": "An indicator with this code already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class IndicatorDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        indicator = Indicator.objects.filter(workspace=workspace, pk=pk).select_related("framework").first()
        if indicator is None:
            return Response({"error": "Indicator not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(IndicatorSerializer(indicator).data, status=status.HTTP_200_OK)

    @require_permission("mee.manage")
    def patch(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        indicator = Indicator.objects.filter(workspace=workspace, pk=pk).select_related("framework").first()
        if indicator is None:
            return Response({"error": "Indicator not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = IndicatorSerializer(indicator, data=request.data, partial=True, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response({"error": "An indicator with this code already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @require_permission("mee.manage")
    def delete(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        indicator = Indicator.objects.filter(workspace=workspace, pk=pk).first()
        if indicator is None:
            return Response({"error": "Indicator not found."}, status=status.HTTP_404_NOT_FOUND)
        Indicator.objects.filter(pk=indicator.pk).update(deleted_at=timezone.now(), is_active=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PeriodListCreateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        qs = MEPeriod.objects.filter(workspace=workspace)
        cadence = request.query_params.get("cadence")
        if cadence:
            qs = qs.filter(cadence=cadence)
        period_status = request.query_params.get("status")
        if period_status:
            qs = qs.filter(status=period_status)
        return Response(MEPeriodSerializer(qs, many=True).data, status=status.HTTP_200_OK)

    @require_permission("mee.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        serializer = MEPeriodSerializer(data=request.data, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save(workspace=workspace)
            except IntegrityError:
                return Response({"error": "A period with this name already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PeriodDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        period = MEPeriod.objects.filter(workspace=workspace, pk=pk).first()
        if period is None:
            return Response({"error": "Period not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(MEPeriodSerializer(period).data, status=status.HTTP_200_OK)

    @require_permission("mee.manage")
    def patch(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        period = MEPeriod.objects.filter(workspace=workspace, pk=pk).first()
        if period is None:
            return Response({"error": "Period not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = MEPeriodSerializer(period, data=request.data, partial=True, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response({"error": "A period with this name already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @require_permission("mee.manage")
    def delete(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        period = MEPeriod.objects.filter(workspace=workspace, pk=pk).first()
        if period is None:
            return Response({"error": "Period not found."}, status=status.HTTP_404_NOT_FOUND)
        MEPeriod.objects.filter(pk=period.pk).update(deleted_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)


class TargetListCreateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def _base_queryset(self, workspace):
        return (
            IndicatorTarget.objects.filter(workspace=workspace)
            .select_related("indicator", "period", "assignee_role", "assignee_team")
            .prefetch_related("assignees")
        )

    @require_permission("mee.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        qs = self._base_queryset(workspace)
        period_id = request.query_params.get("period_id")
        if period_id:
            qs = qs.filter(period_id=period_id)
        indicator_id = request.query_params.get("indicator_id")
        if indicator_id:
            qs = qs.filter(indicator_id=indicator_id)
        framework_id = request.query_params.get("framework_id")
        if framework_id:
            qs = qs.filter(indicator__framework_id=framework_id)
        return Response(TargetSerializer(qs, many=True).data, status=status.HTTP_200_OK)

    @require_permission("mee.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        serializer = TargetSerializer(data=request.data, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response(
                    {"error": "A target already exists for this indicator and period."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class TargetDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def _get_target(self, workspace, pk):
        return (
            IndicatorTarget.objects.filter(workspace=workspace, pk=pk)
            .select_related("indicator", "period", "assignee_role", "assignee_team")
            .prefetch_related("assignees")
            .first()
        )

    @require_permission("mee.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        target = self._get_target(workspace, pk)
        if target is None:
            return Response({"error": "Target not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(TargetSerializer(target).data, status=status.HTTP_200_OK)

    @require_permission("mee.manage")
    def patch(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        target = self._get_target(workspace, pk)
        if target is None:
            return Response({"error": "Target not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = TargetSerializer(target, data=request.data, partial=True, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response(
                    {"error": "A target already exists for this indicator and period."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @require_permission("mee.manage")
    def delete(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        target = IndicatorTarget.objects.filter(workspace=workspace, pk=pk).first()
        if target is None:
            return Response({"error": "Target not found."}, status=status.HTTP_404_NOT_FOUND)
        IndicatorTarget.objects.filter(pk=target.pk).update(deleted_at=timezone.now())
        Evaluation.objects.filter(target=target).update(deleted_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)


class EvaluationListEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def _can_view_all(self, user, workspace):
        return any(
            has_permission(user, workspace, key)
            for key in ("mee.view_all", "mee.manage", "mee.review", "mee.report")
        )

    @require_permission("mee.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        filters = {
            "period_id": _valid_uuid(request.query_params.get("period_id")),
            "indicator_id": _valid_uuid(request.query_params.get("indicator_id")),
            "framework_id": _valid_uuid(request.query_params.get("framework_id")),
            "status": request.query_params.get("status"),
            "responsible_id": _valid_uuid(
                request.query_params.get("responsible_id") or request.query_params.get("assignee_id")
            ),
            "target_id": _valid_uuid(request.query_params.get("target_id")),
        }
        if not self._can_view_all(request.user, workspace):
            filters["responsible_id"] = str(request.user.id)
        qs = build_evaluation_queryset(workspace, filters)
        return Response(EvaluationSerializer(qs, many=True).data, status=status.HTTP_200_OK)


class EvaluationDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        evaluation = (
            Evaluation.objects.filter(workspace=workspace, pk=pk)
            .select_related("indicator", "period", "responsible", "target", "submitted_by", "reviewed_by")
            .first()
        )
        if evaluation is None:
            return Response({"error": "Evaluation not found."}, status=status.HTTP_404_NOT_FOUND)
        elevated = any(
            has_permission(request.user, workspace, key)
            for key in ("mee.view_all", "mee.manage", "mee.review", "mee.report")
        )
        if not elevated and evaluation.responsible_id != request.user.id:
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        return Response(EvaluationSerializer(evaluation).data, status=status.HTTP_200_OK)


class EvaluationSubmitEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.evaluate")
    def post(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        evaluation = (
            Evaluation.objects.filter(workspace=workspace, pk=pk)
            .select_related("indicator", "period", "target")
            .first()
        )
        if evaluation is None:
            return Response({"error": "Evaluation not found."}, status=status.HTTP_404_NOT_FOUND)
        if evaluation.responsible_id != request.user.id and not has_permission(
            request.user, workspace, "mee.manage"
        ):
            return Response(
                {"error": "You can only submit evaluations assigned to you."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            evaluation = submit_evaluation(
                evaluation,
                actual_value=request.data.get("actual_value"),
                actual_text=request.data.get("actual_text", ""),
                notes=request.data.get("notes", ""),
                evidence_url=request.data.get("evidence_url", ""),
                user=request.user,
            )
        except (ValueError, ArithmeticError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(EvaluationSerializer(evaluation).data, status=status.HTTP_200_OK)


class EvaluationReviewEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.review")
    def post(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        evaluation = (
            Evaluation.objects.filter(workspace=workspace, pk=pk)
            .select_related("indicator", "period", "responsible", "target", "submitted_by", "reviewed_by")
            .first()
        )
        if evaluation is None:
            return Response({"error": "Evaluation not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            evaluation = review_evaluation(
                evaluation,
                decision=request.data.get("decision"),
                reviewer=request.user,
                review_notes=request.data.get("review_notes", ""),
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(EvaluationSerializer(evaluation).data, status=status.HTTP_200_OK)


class MEReportSummaryEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def _filters(self, request):
        return {
            "period_id": _valid_uuid(request.query_params.get("period_id")),
            "indicator_id": _valid_uuid(request.query_params.get("indicator_id")),
            "framework_id": _valid_uuid(request.query_params.get("framework_id")),
            "status": request.query_params.get("status"),
            "responsible_id": _valid_uuid(
                request.query_params.get("responsible_id") or request.query_params.get("assignee_id")
            ),
        }

    @require_permission("mee.report")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        return Response(
            summarize_evaluations(workspace, self._filters(request)),
            status=status.HTTP_200_OK,
        )


class MEReportExportEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("mee.report")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        filters = {
            "period_id": _valid_uuid(request.query_params.get("period_id")),
            "indicator_id": _valid_uuid(request.query_params.get("indicator_id")),
            "framework_id": _valid_uuid(request.query_params.get("framework_id")),
            "status": request.query_params.get("status"),
            "responsible_id": _valid_uuid(
                request.query_params.get("responsible_id") or request.query_params.get("assignee_id")
            ),
        }
        qs = build_evaluation_queryset(workspace, filters)
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="mee-evaluations.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "Indicator Code",
                "Indicator",
                "Period",
                "Responsible",
                "Status",
                "Target",
                "Actual",
                "Achievement %",
                "Weighted Score",
                "Submitted At",
                "Reviewed At",
                "Review Notes",
            ]
        )
        for evaluation in qs:
            target_display = (
                evaluation.target.target_text
                if evaluation.indicator.unit == "text"
                else evaluation.target.target_value
            )
            actual_display = (
                evaluation.actual_text
                if evaluation.indicator.unit == "text"
                else evaluation.actual_value
            )
            writer.writerow(
                [
                    evaluation.indicator.code,
                    evaluation.indicator.name,
                    evaluation.period.name,
                    evaluation.responsible.email,
                    evaluation.status,
                    target_display,
                    actual_display,
                    evaluation.achievement_percent,
                    evaluation.weighted_score,
                    evaluation.submitted_at.isoformat() if evaluation.submitted_at else "",
                    evaluation.reviewed_at.isoformat() if evaluation.reviewed_at else "",
                    evaluation.review_notes,
                ]
            )
        return response
