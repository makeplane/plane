# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from ..base import BaseAPIView
from plane.app.permissions import ROLE, allow_permission
from plane.billing.services.entitlements import (
    estimate_rollup_enabled,
    estimate_spend_rejection,
    multiple_estimates_rejection,
)
from plane.db.models import Estimate, EstimatePoint, Issue, IssueEstimateValue, IssueSpendValue, Project, ProjectMember
from plane.db.models.estimate import EstimateType
from plane.utils.estimate_rollup import SUMMED_TYPES, issue_rollup, summed_value_rejection
from plane.utils.estimate_spend import parse_spend
from plane.utils.logged_time import (
    LOGGED_SPEND_MESSAGE,
    LOGGED_SPEND_TYPES,
    logged_time_amount,
    logged_time_amounts_by_issue,
)
from plane.utils.member_rates import auto_cost_spend, can_see_auto_cost
from plane.utils.work_item_history import record_estimate_change
from plane.utils.project_roles import require_manager
from plane.billing.services.entitlements import ESTIMATES_FLAG_CODE


def _find_issue(slug, project_id, issue_id):
    return Issue.objects.filter(pk=issue_id, project_id=project_id, workspace__slug=slug).first()


def _hidden_from_guest(request, project_id, issue):
    """A guest without the "view all" setting only sees the values of work items they created."""
    project = Project.objects.get(pk=project_id)
    is_guest = ProjectMember.objects.filter(
        project_id=project_id, member=request.user, role=ROLE.GUEST.value, is_active=True
    ).exists()
    return is_guest and not project.guest_view_all_features and issue.created_by_id != request.user.id


def _stored_value(model, issue_id, estimate_id):
    """What is stored for one estimate of a work item, as the text its activity shows."""
    row = model.objects.filter(issue_id=issue_id, estimate_id=estimate_id).select_related("estimate_point").first()
    if row is None:
        return None
    if row.estimate_point is not None:
        return row.estimate_point.value
    return getattr(row, "amount", None)


def _logged_spend_rows(user, issue):
    """The spent time and cost of the work item, worked out from its logged time.

    A parent takes them from its sub-work items instead. Cost is shown only to those who
    may see rates, and only while the spend feature is on for the workspace.
    """
    if estimate_spend_rejection(issue.workspace) is not None:
        return []
    rows = []

    time_estimate = Estimate.objects.filter(project_id=issue.project_id, type=EstimateType.TIME, last_used=True).first()
    if time_estimate is not None and summed_value_rejection(issue, time_estimate) is None:
        amount = logged_time_amount(time_estimate, [issue.pk])
        if amount is not None:
            rows.append({"estimate_id": time_estimate.pk, "estimate_point_id": None, "is_auto": True, "amount": amount})

    cost_estimate = Estimate.objects.filter(project_id=issue.project_id, type=EstimateType.COST, last_used=True).first()
    if cost_estimate is not None and can_see_auto_cost(user, issue.project):
        if summed_value_rejection(issue, cost_estimate) is None:
            total = auto_cost_spend(cost_estimate, issue.workspace, [issue.pk]).get(issue.pk)
            if total is not None:
                rows.append({"estimate_id": cost_estimate.pk, "estimate_point_id": None, "is_auto": True, **total})
    return rows


class IssueEstimateValueEndpoint(BaseAPIView):
    """Values of one work item in the project's non primary estimates."""

    feature_flag = ESTIMATES_FLAG_CODE

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        issue = _find_issue(slug, project_id, issue_id)
        if issue is None:
            return Response({"error": "Work item not found"}, status=status.HTTP_404_NOT_FOUND)
        if _hidden_from_guest(request, project_id, issue):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        rows = IssueEstimateValue.objects.filter(issue_id=issue_id).values("estimate_id", "estimate_point_id")
        return Response(list(rows), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def put(self, request, slug, project_id, issue_id, estimate_id):
        issue = _find_issue(slug, project_id, issue_id)
        estimate = Estimate.objects.filter(
            pk=estimate_id, project_id=project_id, workspace__slug=slug, last_used=True
        ).first()
        if issue is None or estimate is None:
            return Response({"error": "Work item or estimate not found"}, status=status.HTTP_404_NOT_FOUND)
        project = Project.objects.select_related("workspace").get(pk=project_id)
        require_manager(request.user, project)
        if project.estimate_id == estimate.pk:
            return Response(
                {"error": "The primary estimate is set on the work item itself"}, status=status.HTTP_400_BAD_REQUEST
            )

        point_id = request.data.get("estimate_point_id")
        if not point_id:
            old = _stored_value(IssueEstimateValue, issue_id, estimate_id)
            IssueEstimateValue.objects.filter(issue_id=issue_id, estimate_id=estimate_id).delete(soft=False)
            record_estimate_change(issue, request.user.pk, "estimate_value", estimate.pk, old, None)
            return Response(status=status.HTTP_204_NO_CONTENT)

        summed = summed_value_rejection(issue, estimate)
        if summed is not None:
            return Response(summed, status=status.HTTP_400_BAD_REQUEST)
        rejection = multiple_estimates_rejection(project.workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        point = EstimatePoint.objects.filter(pk=point_id, estimate_id=estimate_id).first()
        if point is None:
            return Response({"error": "Estimate point not found"}, status=status.HTTP_400_BAD_REQUEST)
        old = _stored_value(IssueEstimateValue, issue_id, estimate_id)
        IssueEstimateValue.objects.update_or_create(
            issue_id=issue_id,
            estimate_id=estimate_id,
            defaults={"estimate_point": point, "project_id": project_id, "workspace_id": project.workspace_id},
        )
        record_estimate_change(issue, request.user.pk, "estimate_value", estimate.pk, old, point.value)
        return Response({"estimate_id": estimate_id, "estimate_point_id": point.pk}, status=status.HTTP_200_OK)


class IssueSpendValueEndpoint(BaseAPIView):
    """Actual spend of one work item, per estimate system of the project."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        issue = _find_issue(slug, project_id, issue_id)
        if issue is None:
            return Response({"error": "Work item not found"}, status=status.HTTP_404_NOT_FOUND)
        if _hidden_from_guest(request, project_id, issue):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        # time and cost spend are never read from stored rows: they are worked out from logged time
        rows = list(
            IssueSpendValue.objects.filter(issue_id=issue_id)
            .exclude(estimate__type__in=LOGGED_SPEND_TYPES)
            .values("estimate_id", "estimate_point_id", "amount")
        )
        rows.extend(_logged_spend_rows(request.user, issue))
        return Response(rows, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def put(self, request, slug, project_id, issue_id, estimate_id):
        issue = _find_issue(slug, project_id, issue_id)
        estimate = Estimate.objects.filter(
            pk=estimate_id, project_id=project_id, workspace__slug=slug, last_used=True
        ).first()
        if issue is None or estimate is None:
            return Response({"error": "Work item or estimate not found"}, status=status.HTTP_404_NOT_FOUND)
        if estimate.type in LOGGED_SPEND_TYPES:
            return Response({"error": LOGGED_SPEND_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)

        fields = parse_spend(estimate, request.data)
        if fields is None:
            old = _stored_value(IssueSpendValue, issue_id, estimate_id)
            IssueSpendValue.objects.filter(issue_id=issue_id, estimate_id=estimate_id).delete(soft=False)
            record_estimate_change(issue, request.user.pk, "spend", estimate.pk, old, None)
            return Response(status=status.HTTP_204_NO_CONTENT)

        summed = summed_value_rejection(issue, estimate)
        if summed is not None:
            return Response(summed, status=status.HTTP_400_BAD_REQUEST)
        project = Project.objects.select_related("workspace").get(pk=project_id)
        rejection = estimate_spend_rejection(project.workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)
        old = _stored_value(IssueSpendValue, issue_id, estimate_id)
        row, _created = IssueSpendValue.objects.update_or_create(
            issue_id=issue_id,
            estimate_id=estimate_id,
            defaults={**fields, "project_id": project_id, "workspace_id": project.workspace_id},
        )
        record_estimate_change(
            issue, request.user.pk, "spend", estimate.pk, old, _stored_value(IssueSpendValue, issue_id, estimate_id)
        )
        return Response(
            {"estimate_id": row.estimate_id, "estimate_point_id": row.estimate_point_id, "amount": row.amount},
            status=status.HTTP_200_OK,
        )


class IssueEstimateRollupEndpoint(BaseAPIView):
    """Points, time and cost a work item takes from its sub-work items."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        issue = _find_issue(slug, project_id, issue_id)
        if issue is None:
            return Response({"error": "Work item not found"}, status=status.HTTP_404_NOT_FOUND)
        if _hidden_from_guest(request, project_id, issue):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        return Response(issue_rollup(issue, viewer=request.user), status=status.HTTP_200_OK)


class ProjectEstimateValuesEndpoint(BaseAPIView):
    """Values of the project's work items in its non primary estimates, for the Analytic attribute insights.

    The primary estimate keeps its values on the work item itself, so it is not listed here.
    A guest without the "view all" setting only sees the work items they created.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        project = Project.objects.get(pk=project_id, workspace__slug=slug)
        rows = IssueEstimateValue.objects.filter(
            project_id=project_id,
            workspace__slug=slug,
            deleted_at__isnull=True,
            issue__deleted_at__isnull=True,
        )
        is_guest = ProjectMember.objects.filter(
            project_id=project_id, member=request.user, role=ROLE.GUEST.value, is_active=True
        ).exists()
        if is_guest and not project.guest_view_all_features:
            rows = rows.filter(issue__created_by_id=request.user.id)
        return Response(
            list(rows.values("issue_id", "estimate_id", "estimate_point_id")),
            status=status.HTTP_200_OK,
        )


class ProjectSpendValuesEndpoint(BaseAPIView):
    """Actual spend of the project's work items per estimate system, for the Analytic attribute insights.

    Points and categories come from the stored spend. Time and cost are worked out from finished logged
    time, the same as the spend of a work item. A parent with sub-work items takes its points, time and
    cost from them, so its own values are left out while the estimate rollup is on. A guest without the
    "view all" setting only sees the work items they created.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        project = Project.objects.select_related("workspace").get(pk=project_id, workspace__slug=slug)
        rejection = estimate_spend_rejection(project.workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        issues = Issue.issue_objects.filter(project_id=project_id, workspace__slug=slug)
        is_guest = ProjectMember.objects.filter(
            project_id=project_id, member=request.user, role=ROLE.GUEST.value, is_active=True
        ).exists()
        if is_guest and not project.guest_view_all_features:
            issues = issues.filter(created_by_id=request.user.id)
        issue_ids = list(issues.values_list("id", flat=True))
        rollup = estimate_rollup_enabled(project.workspace)
        parent_ids = (
            set(
                Issue.issue_objects.filter(project_id=project_id, parent_id__isnull=False).values_list(
                    "parent_id", flat=True
                )
            )
            if rollup
            else set()
        )

        rows = []
        stored = IssueSpendValue.objects.filter(issue_id__in=issue_ids).exclude(estimate__type__in=LOGGED_SPEND_TYPES)
        for row in stored.values("issue_id", "estimate_id", "estimate_point_id", "amount", "estimate__type"):
            if row["estimate__type"] in SUMMED_TYPES and row["issue_id"] in parent_ids:
                continue
            rows.append({k: row[k] for k in ("issue_id", "estimate_id", "estimate_point_id", "amount")})

        estimates = Estimate.objects.filter(project_id=project_id, last_used=True, type__in=LOGGED_SPEND_TYPES)
        plain_ids = [pk for pk in issue_ids if pk not in parent_ids]
        for estimate in estimates:
            if estimate.type == EstimateType.TIME:
                amounts = logged_time_amounts_by_issue(estimate, plain_ids)
            elif can_see_auto_cost(request.user, project):
                priced = auto_cost_spend(estimate, project.workspace, plain_ids)
                amounts = {pk: total["amount"] for pk, total in priced.items() if total["amount"] is not None}
            else:
                amounts = {}
            for pk, amount in amounts.items():
                rows.append({"issue_id": pk, "estimate_id": estimate.pk, "estimate_point_id": None, "amount": amount})
        return Response(rows, status=status.HTTP_200_OK)
