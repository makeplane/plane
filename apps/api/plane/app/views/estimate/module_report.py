# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from decimal import Decimal, InvalidOperation

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from ..base import BaseAPIView
from plane.app.permissions import ROLE, allow_permission
from plane.billing.services.entitlements import (
    estimate_rollup_enabled,
    estimate_spend_rejection,
    project_report_rejection,
    project_report_work_items_rejection,
)
from plane.db.models import Estimate, Issue, IssueSpendValue, Module, ModuleIssue, Project
from plane.db.models.estimate import EstimateType
from plane.utils.estimate_rollup import SUMMED_TYPES
from plane.utils.logged_time import logged_time_amounts_by_issue
from plane.utils.member_rates import auto_cost_spend, can_see_auto_cost
from plane.utils.module_report import build_module_report, build_work_item_report
from plane.utils.project_dashboard import visible_work_items


# The work items count is offered beside the estimates: each work item is one unit of it, so every project
# has at least one attribute to report on, even one with no estimates.
WORK_ITEMS_ATTRIBUTE_ID = "work_items"
WORK_ITEMS_ATTRIBUTE_TYPE = "work_items"


def _typed_spend(estimate, issue_ids):
    """Spend entered by hand: an amount, or a value picked from the scale. A value that is not a number is skipped."""
    totals = {}
    rows = IssueSpendValue.objects.filter(issue_id__in=issue_ids, estimate=estimate).values_list(
        "issue_id", "amount", "estimate_point__value"
    )
    for issue_id, amount, point_value in rows:
        try:
            number = amount if amount is not None else Decimal(point_value or "")
        except InvalidOperation:
            continue
        if number.is_finite():
            totals[issue_id] = totals.get(issue_id, 0) + number
    return totals


def _attribute_values(user, project, estimate, issue_ids, parent_ids):
    """Attribute amount per work item, keyed by id text, or None when the attribute has no value here.

    The amounts come from the same sources as the Analytic spend: stored spend for points and
    categories, logged time for time, and the auto cost for cost. Under the estimate rollup a
    parent's points, time and cost come from its sub-work items, so the parent is left out.
    """
    if estimate is None or estimate_spend_rejection(project.workspace) is not None:
        return None

    rollup = estimate_rollup_enabled(project.workspace)
    value_ids = [pk for pk in issue_ids if not (rollup and estimate.type in SUMMED_TYPES and pk in parent_ids)]

    if estimate.type == EstimateType.TIME:
        raw = logged_time_amounts_by_issue(estimate, value_ids)
    elif estimate.type == EstimateType.COST:
        if not can_see_auto_cost(user, project):
            return None
        priced = auto_cost_spend(estimate, project.workspace, value_ids)
        raw = {pk: total["amount"] for pk, total in priced.items() if total["amount"] is not None}
    else:
        raw = _typed_spend(estimate, value_ids)

    return {str(pk): amount for pk, amount in raw.items() if amount is not None}


class ProjectModuleReportEndpoint(BaseAPIView):
    """Module progress of a project for one attribute, read by the Home project report.

    ``estimate_id`` picks the attribute. Without it the work items count is used when the plan offers it, and
    the primary attribute otherwise. ``estimate_id=work_items`` picks the work items count. A guest without
    the "view all" setting only counts the work items they created.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        project = Project.objects.select_related("workspace").filter(pk=project_id, workspace__slug=slug).first()
        if project is None:
            return Response({"error": "Project not found"}, status=status.HTTP_404_NOT_FOUND)
        rejection = project_report_rejection(project.workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        # the work items count is a flag of its own: a plan that does not grant it neither offers nor serves it
        work_items_rejection = project_report_work_items_rejection(project.workspace)
        work_items_offered = work_items_rejection is None

        estimates = list(Estimate.objects.filter(project_id=project_id, last_used=True).order_by("created_at"))
        requested = request.query_params.get("estimate_id")
        counted = requested == WORK_ITEMS_ATTRIBUTE_ID
        if counted and not work_items_offered:
            return Response(work_items_rejection, status=status.HTTP_403_FORBIDDEN)
        selected = None
        if requested and not counted:
            selected = next((estimate for estimate in estimates if str(estimate.id) == requested), None)
            if selected is None:
                return Response({"error": "Attribute not found"}, status=status.HTTP_400_BAD_REQUEST)
        elif not requested and not work_items_offered:
            selected = next((estimate for estimate in estimates if estimate.id == project.estimate_id), None)
            selected = selected or (estimates[0] if estimates else None)
        # the work items count is the default when the plan offers it, and the only attribute of a project
        # with no estimate; without the plan's grant the primary estimate stays the default
        counted = counted or (work_items_offered and (not requested or selected is None))

        modules = list(
            Module.objects.filter(project_id=project_id, archived_at__isnull=True).values(
                "id", "name", "level", "status", "parent_id"
            )
        )

        issues = visible_work_items(project, request.user)
        visible = list(issues.values("id", "state__group", "priority"))
        visible_ids = {row["id"] for row in visible}
        done_ids = {str(row["id"]) for row in visible if row["state__group"] == "completed"}
        # a parent is found from all the project's work items, as the spend endpoint does
        parent_ids = set(
            Issue.issue_objects.filter(project_id=project_id, parent_id__isnull=False).values_list(
                "parent_id", flat=True
            )
        )

        pairs = list(
            ModuleIssue.objects.filter(
                project_id=project_id,
                module_id__in=[module["id"] for module in modules],
                issue_id__in=visible_ids,
                deleted_at__isnull=True,
            ).values_list("module_id", "issue_id")
        )
        module_issue_ids = {issue_id for _, issue_id in pairs}

        if counted:
            values = {str(pk): Decimal(1) for pk in module_issue_ids}
        else:
            values = _attribute_values(
                request.user,
                project,
                selected,
                list(module_issue_ids),
                parent_ids,
            )

        report = build_module_report(
            modules=[
                {
                    "id": str(module["id"]),
                    "name": module["name"],
                    "level": module["level"],
                    "status": module["status"],
                    "parent_id": str(module["parent_id"]) if module["parent_id"] else None,
                }
                for module in modules
            ],
            module_issues=[(str(module_id), str(issue_id)) for module_id, issue_id in pairs],
            done_ids=done_ids,
            values=values,
        )
        return Response(
            {
                "selected_attribute_id": (
                    WORK_ITEMS_ATTRIBUTE_ID if counted else (str(selected.id) if selected is not None else None)
                ),
                "attributes": [
                    {
                        "id": str(estimate.id),
                        "name": estimate.name,
                        "type": estimate.type,
                        "is_primary": estimate.id == project.estimate_id,
                        "currency": estimate.currency,
                    }
                    for estimate in estimates
                ]
                + (
                    [
                        {
                            "id": WORK_ITEMS_ATTRIBUTE_ID,
                            "name": "Work items",
                            "type": WORK_ITEMS_ATTRIBUTE_TYPE,
                            "is_primary": False,
                        }
                    ]
                    if work_items_offered
                    else []
                ),
                "value_available": values is not None,
                **report,
                **build_work_item_report((row["state__group"], row["priority"]) for row in visible),
            },
            status=status.HTTP_200_OK,
        )
