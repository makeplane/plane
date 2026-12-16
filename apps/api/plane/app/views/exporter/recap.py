# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from collections import Counter
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Issue, Project, StateGroup, User, Workspace, WorkspaceMember
from plane.utils.exporters.recap_excel import generate_recap_workbook
from plane.utils.exporters.schemas.issue import get_issue_last_cycles_dict

from .. import BaseAPIView

VALID_STATE_GROUPS = {sg.value for sg in StateGroup if sg != StateGroup.TRIAGE}
PREVIEW_LIMIT = 100


def _parse_iso_date(raw: Any) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def _parse_uuid_list(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, str):
        candidates = [item.strip() for item in raw.split(",") if item.strip()]
    elif isinstance(raw, list):
        candidates = [str(item).strip() for item in raw if str(item).strip()]
    else:
        return []

    valid: list[str] = []
    for candidate in candidates:
        try:
            valid.append(str(UUID(candidate)))
        except ValueError:
            continue
    return valid


def _parse_state_groups(raw: Any) -> list[str]:
    if not raw:
        return [StateGroup.COMPLETED.value]
    if isinstance(raw, str):
        candidates = [item.strip().lower() for item in raw.split(",") if item.strip()]
    elif isinstance(raw, list):
        candidates = [str(item).strip().lower() for item in raw if str(item).strip()]
    else:
        return [StateGroup.COMPLETED.value]

    valid = [sg for sg in candidates if sg in VALID_STATE_GROUPS]
    return valid or [StateGroup.COMPLETED.value]


def _parse_bool(raw: Any, default: bool = True) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    return str(raw).strip().lower() in ("true", "1", "yes")


def _format_user_name(user: User) -> str:
    full_name = f"{user.first_name or ''} {user.last_name or ''}".strip()
    return full_name or user.display_name or user.email


def _build_recap_data(request, slug: str, params: dict[str, Any]) -> tuple[dict[str, Any] | None, Response | None]:
    workspace = Workspace.objects.filter(slug=slug).first()
    if not workspace:
        return None, Response({"error": "Workspace not found"}, status=status.HTTP_404_NOT_FOUND)

    is_workspace_admin = WorkspaceMember.objects.filter(
        workspace=workspace,
        member=request.user,
        role=ROLE.ADMIN.value,
        is_active=True,
    ).exists()

    today = timezone.localdate()
    default_start = today - timedelta(days=30)

    raw_start = params.get("start_date")
    raw_end = params.get("end_date")
    start_dt = _parse_iso_date(raw_start) if raw_start else default_start
    end_dt = _parse_iso_date(raw_end) if raw_end else today

    if (raw_start and start_dt is None) or (raw_end and end_dt is None):
        return None, Response(
            {"error": "Format tanggal tidak valid. Gunakan format YYYY-MM-DD."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if start_dt and end_dt and start_dt > end_dt:
        return None, Response(
            {"error": "Tanggal mulai tidak boleh lebih besar dari tanggal selesai."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    accessible_project_ids = set(
        str(pid)
        for pid in Project.objects.filter(
            workspace=workspace,
            project_projectmember__member=request.user,
            project_projectmember__is_active=True,
            archived_at__isnull=True,
        ).values_list("id", flat=True)
    )

    requested_project_ids = _parse_uuid_list(params.get("project_ids"))
    if requested_project_ids:
        target_project_ids = [pid for pid in requested_project_ids if pid in accessible_project_ids]
    else:
        target_project_ids = list(accessible_project_ids)

    state_groups = _parse_state_groups(params.get("state_groups"))
    include_archived = _parse_bool(params.get("include_archived"), default=True)

    # Assignee scope: members are always scoped to their own tasks; admins can choose mine / all / specific members
    scope = str(params.get("scope") or "mine").strip().lower()
    requested_assignee_ids = _parse_uuid_list(params.get("assignee_ids"))

    if is_workspace_admin and requested_assignee_ids:
        assignee_filter_ids: list[str] | None = requested_assignee_ids
        users = User.objects.filter(id__in=requested_assignee_ids)
        assignee_scope_label = ", ".join(_format_user_name(u) for u in users) or "Member Terpilih"
    elif is_workspace_admin and scope == "all":
        assignee_filter_ids = None
        assignee_scope_label = "Semua Member Workspace"
    else:
        assignee_filter_ids = [str(request.user.id)]
        assignee_scope_label = _format_user_name(request.user)

    base_qs = (
        Issue.objects.filter(
            workspace=workspace,
            project_id__in=target_project_ids,
            is_draft=False,
            project__archived_at__isnull=True,
        )
        .exclude(state__group=StateGroup.TRIAGE.value)
        .filter(state__group__in=state_groups)
    )

    if not include_archived:
        base_qs = base_qs.filter(archived_at__isnull=True)

    if assignee_filter_ids is not None:
        base_qs = base_qs.filter(assignees__id__in=assignee_filter_ids)

    # Apply date filter
    if start_dt and end_dt:
        completed_date_q = Q(completed_at__date__gte=start_dt, completed_at__date__lte=end_dt) | Q(
            completed_at__isnull=True,
            updated_at__date__gte=start_dt,
            updated_at__date__lte=end_dt,
        )
        if set(state_groups) == {StateGroup.COMPLETED.value}:
            base_qs = base_qs.filter(completed_date_q)
        else:
            active_date_q = (
                Q(updated_at__date__gte=start_dt, updated_at__date__lte=end_dt)
                | Q(start_date__gte=start_dt, start_date__lte=end_dt)
                | Q(target_date__gte=start_dt, target_date__lte=end_dt)
            )
            base_qs = base_qs.filter(
                (Q(state__group=StateGroup.COMPLETED.value) & completed_date_q)
                | (~Q(state__group=StateGroup.COMPLETED.value) & active_date_q)
            )

    issues_qs = (
        base_qs.distinct()
        .select_related("project", "state", "estimate_point")
        .prefetch_related("assignees", "labels", "issue_module__module")
        .order_by("-completed_at", "-updated_at")
    )

    issues = list(issues_qs)
    last_cycles = get_issue_last_cycles_dict(issues_qs)

    rows: list[dict[str, Any]] = []
    project_counter: Counter[tuple[str, str]] = Counter()
    priority_counter: Counter[str] = Counter()
    state_group_counter: Counter[str] = Counter()
    completed_tasks = 0

    for issue in issues:
        project_id_str = str(issue.project_id)
        project_name = issue.project.name if issue.project else ""
        identifier = f"{issue.project.identifier}-{issue.sequence_id}" if issue.project else str(issue.sequence_id)
        state_name = issue.state.name if issue.state else ""
        state_group = issue.state.group if issue.state else ""
        priority = issue.priority or "none"

        if state_group == StateGroup.COMPLETED.value:
            completed_tasks += 1

        project_counter[(project_id_str, project_name)] += 1
        priority_counter[priority] += 1
        state_group_counter[state_group] += 1

        assignee_names = ", ".join(_format_user_name(a) for a in issue.assignees.all())
        label_names = ", ".join(label.name for label in issue.labels.all())
        module_names = ", ".join(
            im.module.name for im in issue.issue_module.all() if getattr(im, "module", None)
        )
        cycle_issue = last_cycles.get(issue.id)
        cycle_name = cycle_issue.cycle.name if cycle_issue and cycle_issue.cycle else ""

        completed_str = (
            timezone.localtime(issue.completed_at).strftime("%Y-%m-%d %H:%M") if issue.completed_at else ""
        )
        start_str = issue.start_date.isoformat() if issue.start_date else ""
        target_str = issue.target_date.isoformat() if issue.target_date else ""
        estimate_str = str(issue.estimate_point.value) if issue.estimate_point else ""

        rows.append(
            {
                "id": str(issue.id),
                "identifier": identifier,
                "name": issue.name,
                "project_id": project_id_str,
                "project_name": project_name,
                "state_name": state_name,
                "state_group": state_group,
                "priority": priority,
                "assignees": assignee_names,
                "labels": label_names,
                "cycle_name": cycle_name,
                "modules": module_names,
                "start_date": start_str,
                "target_date": target_str,
                "completed_at": completed_str,
                "estimate": estimate_str,
                "description": (issue.description_stripped or "").strip(),
            }
        )

    by_project = [
        {"project_id": pid, "project_name": pname, "count": count}
        for (pid, pname), count in project_counter.most_common()
    ]

    recap_data = {
        "workspace_name": workspace.name,
        "workspace_slug": workspace.slug,
        "period_start": start_dt.isoformat() if start_dt else None,
        "period_end": end_dt.isoformat() if end_dt else None,
        "assignee_scope_label": assignee_scope_label,
        "state_groups": state_groups,
        "is_workspace_admin": is_workspace_admin,
        "generated_at": timezone.localtime(timezone.now()).strftime("%Y-%m-%d %H:%M"),
        "summary": {
            "total_tasks": len(rows),
            "completed_tasks": completed_tasks,
            "total_projects": len(by_project),
            "by_project": by_project,
            "by_priority": dict(priority_counter),
            "by_state_group": dict(state_group_counter),
        },
        "rows": rows,
    }
    return recap_data, None


class WorkRecapPreviewEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        params = {
            "start_date": request.GET.get("start_date"),
            "end_date": request.GET.get("end_date"),
            "project_ids": request.GET.get("project_ids"),
            "assignee_ids": request.GET.get("assignee_ids"),
            "state_groups": request.GET.get("state_groups"),
            "include_archived": request.GET.get("include_archived"),
            "scope": request.GET.get("scope"),
        }
        recap_data, error_response = _build_recap_data(request, slug, params)
        if error_response is not None:
            return error_response

        rows = recap_data["rows"]
        return Response(
            {
                "workspace_name": recap_data["workspace_name"],
                "period": {
                    "start_date": recap_data["period_start"],
                    "end_date": recap_data["period_end"],
                },
                "assignee_scope_label": recap_data["assignee_scope_label"],
                "state_groups": recap_data["state_groups"],
                "is_workspace_admin": recap_data["is_workspace_admin"],
                "summary": recap_data["summary"],
                "total_count": len(rows),
                "items": rows[:PREVIEW_LIMIT],
            },
            status=status.HTTP_200_OK,
        )


class WorkRecapExportEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        recap_data, error_response = _build_recap_data(request, slug, request.data)
        if error_response is not None:
            return error_response

        xlsx_bytes = generate_recap_workbook(recap_data)
        start_part = recap_data["period_start"] or "all"
        end_part = recap_data["period_end"] or "all"
        filename = f"work-recap-{slug}-{start_part}_to_{end_part}.xlsx"

        response = HttpResponse(
            xlsx_bytes,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Access-Control-Expose-Headers"] = "Content-Disposition"
        return response
