# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""BIH portfolios: group projects, track their dates/status/health, roll up progress.

Visibility rule (same as Plane Pro initiatives: computed per viewer): a portfolio only ever
shows projects the requester can read in Plane itself, i.e. an active ProjectMember with role
ADMIN/MEMBER, or GUEST on a project with guest_view_all_features. Other linked projects are only
counted (`hidden_project_count`), never named. Workspace guests get no access at all.
Only workspace ADMINs manage portfolios; adding a project also requires reading it.
"""

from datetime import date
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.app.views.base import BaseAPIView
from plane.db.models import (
    Cycle,
    Issue,
    IssueActivity,
    Module,
    Portfolio,
    PortfolioProject,
    Project,
    ProjectMember,
    ProjectPlanning,
    ProjectUpdate,
    Workspace,
    WorkspaceMember,
)

DONE_GROUPS = ("completed", "cancelled")
CLOSED_PLANNING_STATES = ("completed", "cancelled")
STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def readable_project_ids(user, slug):
    """Project ids whose work items the user may read in Plane (never deleted ones)."""
    return set(
        ProjectMember.objects.filter(
            Q(role__gte=ROLE.MEMBER.value) | Q(role=ROLE.GUEST.value, project__guest_view_all_features=True),
            member=user,
            workspace__slug=slug,
            is_active=True,
            project__deleted_at__isnull=True,
        ).values_list("project_id", flat=True)
    )


def _project_role(user, project_id):
    member = ProjectMember.objects.filter(member=user, project_id=project_id, is_active=True).first()
    return member.role if member else None


def _is_workspace_admin(user, slug):
    return WorkspaceMember.objects.filter(
        member=user, workspace__slug=slug, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def _user(user):
    if not user:
        return None
    return {"id": str(user.id), "display_name": user.display_name, "avatar_url": user.avatar_url}


def _date(value):
    return value.isoformat() if value else None


def _today():
    return timezone.localdate()


def _parse_date(payload, key):
    """Returns (present, value). Raises ValueError on a malformed date."""
    if key not in payload:
        return False, None
    raw = payload.get(key)
    return True, (date.fromisoformat(raw) if raw else None)


def _check_range(start, target):
    if start and target and start > target:
        raise ValueError("start_date must be on or before target_date")


def _progress(project_ids):
    """{project_id: {group: count, ..., total, completed, percent, overdue}} from live work items."""
    today = _today()
    rows = (
        Issue.issue_objects.filter(project_id__in=project_ids)
        .values("project_id", "state__group")
        .annotate(count=Count("id"))
    )
    result = {pid: {g: 0 for g in STATE_GROUPS} | {"overdue": 0} for pid in project_ids}
    for row in rows:
        group = row["state__group"] or "backlog"
        result[row["project_id"]][group] = result[row["project_id"]].get(group, 0) + row["count"]
    overdue = (
        Issue.issue_objects.filter(project_id__in=project_ids, target_date__lt=today)
        .exclude(state__group__in=DONE_GROUPS)
        .values("project_id")
        .annotate(count=Count("id"))
    )
    for row in overdue:
        result[row["project_id"]]["overdue"] = row["count"]
    for counts in result.values():
        counts["total"] = sum(counts[g] for g in STATE_GROUPS)
        counted = counts["total"] - counts["cancelled"]
        counts["percent"] = round(100 * counts["completed"] / counted) if counted else 0
    return result


def _milestones(project_ids):
    """Plane modules with a target date act as project milestones (no separate entity)."""
    live = Q(
        issue_module__deleted_at__isnull=True,
        issue_module__issue__deleted_at__isnull=True,
        issue_module__issue__archived_at__isnull=True,
        issue_module__issue__is_draft=False,
    )
    modules = (
        Module.objects.filter(project_id__in=project_ids, archived_at__isnull=True, target_date__isnull=False)
        .annotate(
            total_issues=Count("issue_module__issue", filter=live, distinct=True),
            completed_issues=Count(
                "issue_module__issue",
                filter=live & Q(issue_module__issue__state__group="completed"),
                distinct=True,
            ),
            cancelled_issues=Count(
                "issue_module__issue",
                filter=live & Q(issue_module__issue__state__group="cancelled"),
                distinct=True,
            ),
        )
        .order_by("target_date")
    )
    result = {pid: [] for pid in project_ids}
    for module in modules:
        counted = module.total_issues - module.cancelled_issues
        result[module.project_id].append(
            {
                "id": str(module.id),
                "name": module.name,
                "status": module.status,
                "start_date": _date(module.start_date),
                "target_date": _date(module.target_date),
                "total_issues": module.total_issues,
                "completed_issues": module.completed_issues,
                "percent": round(100 * module.completed_issues / counted) if counted else 0,
            }
        )
    return result


def _update_payload(update):
    return {
        "id": str(update.id),
        "project_id": str(update.project_id),
        "health": update.health,
        "description": update.description,
        "completed_issues": update.completed_issues,
        "total_issues": update.total_issues,
        "created_at": update.created_at.isoformat(),
        "updated_at": update.updated_at.isoformat(),
        "created_by": _user(update.created_by),
    }


def project_rows(project_ids, user):
    """Rich, read-only rows for projects the caller already proved it can read."""
    project_ids = [UUID(str(pid)) for pid in project_ids]
    if not project_ids:
        return []
    today = _today()
    projects = (
        Project.objects.filter(id__in=project_ids)
        .select_related("project_lead")
        .annotate(
            member_count=Count("project_projectmember", filter=Q(project_projectmember__is_active=True), distinct=True),
        )
    )
    plannings = {p.project_id: p for p in ProjectPlanning.objects.filter(project_id__in=project_ids)}
    progress = _progress(project_ids)
    milestones = _milestones(project_ids)
    latest = {
        u.project_id: u
        for u in ProjectUpdate.objects.filter(project_id__in=project_ids)
        .select_related("created_by")
        .order_by("project_id", "-created_at")
        .distinct("project_id")
    }
    last_issue_activity = dict(
        Issue.issue_objects.filter(project_id__in=project_ids)
        .values("project_id")
        .annotate(last=Max("updated_at"))
        .values_list("project_id", "last")
    )
    roles = dict(
        ProjectMember.objects.filter(member=user, project_id__in=project_ids, is_active=True).values_list(
            "project_id", "role"
        )
    )
    active_cycles = {}
    now = timezone.now()
    for cycle in Cycle.objects.filter(
        project_id__in=project_ids, archived_at__isnull=True, start_date__lte=now, end_date__gte=now
    ).order_by("start_date"):
        active_cycles.setdefault(cycle.project_id, {"id": str(cycle.id), "name": cycle.name, "end_date": _date(cycle.end_date)})

    rows = []
    for project in projects:
        planning = plannings.get(project.id)
        state = planning.state if planning else "draft"
        target = planning.target_date if planning else None
        update = latest.get(project.id)
        last_activity = max(filter(None, [last_issue_activity.get(project.id), project.updated_at]))
        rows.append(
            {
                "id": str(project.id),
                "name": project.name,
                "identifier": project.identifier,
                "logo_props": project.logo_props,
                "network": project.network,
                "archived_at": _date(project.archived_at),
                "project_lead": _user(project.project_lead),
                "member_count": project.member_count,
                "my_role": roles.get(project.id),
                "planning": {
                    "state": state,
                    "priority": planning.priority if planning else "none",
                    "start_date": _date(planning.start_date) if planning else None,
                    "target_date": _date(target),
                },
                "progress": progress[project.id],
                "milestones": milestones[project.id],
                "active_cycle": active_cycles.get(project.id),
                "latest_update": _update_payload(update) if update else None,
                "health": update.health if update else None,
                "is_overdue": bool(target and target < today and state not in CLOSED_PLANNING_STATES),
                "last_activity_at": last_activity.isoformat() if last_activity else None,
            }
        )
    order = {str(pid): i for i, pid in enumerate(project_ids)}
    rows.sort(key=lambda r: order[r["id"]])
    return rows


def summarize(rows, hidden_count):
    total_issues = sum(r["progress"]["total"] - r["progress"]["cancelled"] for r in rows)
    completed_issues = sum(r["progress"]["completed"] for r in rows)
    return {
        "total_projects": len(rows),
        "hidden_project_count": hidden_count,
        "completed_projects": sum(1 for r in rows if r["planning"]["state"] == "completed"),
        "in_progress_projects": sum(1 for r in rows if r["planning"]["state"] in ("execution", "monitoring")),
        "at_risk_projects": sum(1 for r in rows if r["health"] in ("at_risk", "off_track")),
        "overdue_projects": sum(1 for r in rows if r["is_overdue"]),
        "state_distribution": {
            s: sum(1 for r in rows if r["planning"]["state"] == s) for s, _ in ProjectPlanning.STATE_CHOICES
        },
        "health_distribution": {
            h: sum(1 for r in rows if r["health"] == h) for h in ("on_track", "at_risk", "off_track")
        }
        | {"none": sum(1 for r in rows if not r["health"])},
        "total_issues": total_issues,
        "completed_issues": completed_issues,
        "percent": round(100 * completed_issues / total_issues) if total_issues else 0,
    }


def _portfolio_payload(portfolio, readable, user, with_projects):
    linked = [
        str(pid)
        for pid in portfolio.portfolio_projects.filter(project__deleted_at__isnull=True).values_list(
            "project_id", flat=True
        )
    ]
    visible = [pid for pid in linked if pid in readable]
    rows = project_rows(visible, user)
    payload = {
        "id": str(portfolio.id),
        "name": portfolio.name,
        "description": portfolio.description,
        "logo_props": portfolio.logo_props,
        "lead": _user(portfolio.lead),
        "state": portfolio.state,
        "start_date": _date(portfolio.start_date),
        "target_date": _date(portfolio.target_date),
        "archived_at": portfolio.archived_at.isoformat() if portfolio.archived_at else None,
        "created_at": portfolio.created_at.isoformat(),
        "updated_at": portfolio.updated_at.isoformat(),
        "created_by": _user(portfolio.created_by),
        "project_ids": visible,
        "summary": summarize(rows, len(linked) - len(visible)),
    }
    if with_projects:
        payload["projects"] = rows
    return payload


def _apply_portfolio_fields(portfolio, payload, workspace):
    if "name" in payload:
        name = (payload.get("name") or "").strip()
        if not name:
            raise ValueError("name is required")
        if len(name) > 255:
            raise ValueError("name is too long")
        portfolio.name = name
    if "description" in payload:
        portfolio.description = payload.get("description") or ""
    if "logo_props" in payload:
        if not isinstance(payload.get("logo_props") or {}, dict):
            raise ValueError("logo_props must be an object")
        portfolio.logo_props = payload.get("logo_props") or {}
    if "state" in payload:
        if payload["state"] not in dict(Portfolio.STATE_CHOICES):
            raise ValueError("invalid state")
        portfolio.state = payload["state"]
    if "lead_id" in payload:
        lead_id = payload.get("lead_id")
        if lead_id and not WorkspaceMember.objects.filter(
            workspace=workspace, member_id=lead_id, is_active=True
        ).exists():
            raise ValueError("lead must be a workspace member")
        portfolio.lead_id = lead_id or None
    for key in ("start_date", "target_date"):
        present, value = _parse_date(payload, key)
        if present:
            setattr(portfolio, key, value)
    _check_range(portfolio.start_date, portfolio.target_date)
    if "archived" in payload:
        portfolio.archived_at = timezone.now() if payload["archived"] else None


class PortfolioEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, portfolio_id=None):
        readable = {str(pid) for pid in readable_project_ids(request.user, slug)}
        portfolios = Portfolio.objects.filter(workspace__slug=slug).select_related("lead", "created_by")
        if portfolio_id:
            portfolio = portfolios.filter(id=portfolio_id).first()
            if not portfolio:
                return _error("Portfolio not found", status.HTTP_404_NOT_FOUND)
            return Response(_portfolio_payload(portfolio, readable, request.user, with_projects=True))
        return Response([_portfolio_payload(p, readable, request.user, with_projects=False) for p in portfolios])

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        portfolio = Portfolio(workspace=workspace)
        try:
            if not (request.data.get("name") or "").strip():
                raise ValueError("name is required")
            _apply_portfolio_fields(portfolio, request.data, workspace)
        except ValueError as exc:
            return _error(str(exc))
        portfolio.save()
        readable = {str(pid) for pid in readable_project_ids(request.user, slug)}
        return Response(_portfolio_payload(portfolio, readable, request.user, True), status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, portfolio_id):
        portfolio = Portfolio.objects.filter(workspace__slug=slug, id=portfolio_id).first()
        if not portfolio:
            return _error("Portfolio not found", status.HTTP_404_NOT_FOUND)
        try:
            _apply_portfolio_fields(portfolio, request.data, portfolio.workspace)
        except ValueError as exc:
            return _error(str(exc))
        portfolio.save()
        readable = {str(pid) for pid in readable_project_ids(request.user, slug)}
        return Response(_portfolio_payload(portfolio, readable, request.user, True))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, portfolio_id):
        portfolio = Portfolio.objects.filter(workspace__slug=slug, id=portfolio_id).first()
        if not portfolio:
            return _error("Portfolio not found", status.HTTP_404_NOT_FOUND)
        # Only the links go; the projects themselves are never touched.
        with transaction.atomic():
            PortfolioProject.objects.filter(portfolio=portfolio).delete(soft=False)
            portfolio.delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PortfolioProjectEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, portfolio_id):
        portfolio = Portfolio.objects.filter(workspace__slug=slug, id=portfolio_id).first()
        if not portfolio:
            return _error("Portfolio not found", status.HTTP_404_NOT_FOUND)
        project_ids = request.data.get("project_ids")
        if not isinstance(project_ids, list) or not project_ids:
            return _error("project_ids must be a non-empty list")
        readable = {str(pid) for pid in readable_project_ids(request.user, slug)}
        requested = {str(pid) for pid in project_ids}
        if not requested <= readable:
            # Same answer for "does not exist" and "not yours", so ids cannot be probed.
            return _error("You can only add projects you are a member of", status.HTTP_403_FORBIDDEN)
        existing = {
            str(pid) for pid in PortfolioProject.objects.filter(portfolio=portfolio).values_list("project_id", flat=True)
        }
        try:
            with transaction.atomic():
                PortfolioProject.objects.bulk_create(
                    [
                        PortfolioProject(portfolio=portfolio, project_id=pid, workspace_id=portfolio.workspace_id)
                        for pid in sorted(requested - existing)
                    ]
                )
        except IntegrityError:
            pass  # a concurrent add of the same project; the unique constraint already holds the row
        portfolio.save(update_fields=["updated_at"])
        return Response(_portfolio_payload(portfolio, readable, request.user, True), status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, portfolio_id, project_id):
        portfolio = Portfolio.objects.filter(workspace__slug=slug, id=portfolio_id).first()
        if not portfolio:
            return _error("Portfolio not found", status.HTTP_404_NOT_FOUND)
        # Removes the link only; the project is untouched.
        PortfolioProject.objects.filter(portfolio=portfolio, project_id=project_id).delete(soft=False)
        portfolio.save(update_fields=["updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class PortfolioProjectDetailEndpoint(BaseAPIView):
    """Everything the portfolio side panel shows for one project, in one call."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, project_id):
        if project_id not in readable_project_ids(request.user, slug):
            return _error("Project not found", status.HTTP_404_NOT_FOUND)
        row = project_rows([str(project_id)], request.user)[0]
        members = (
            ProjectMember.objects.filter(project_id=project_id, is_active=True, member__is_bot=False)
            .select_related("member")
            .order_by("-role", "member__display_name")
        )
        now = timezone.now()
        cycles = Cycle.objects.filter(project_id=project_id, archived_at__isnull=True).filter(
            Q(end_date__gte=now) | Q(end_date__isnull=True)
        ).order_by("start_date")[:5]
        activity = (
            IssueActivity.objects.filter(
                project_id=project_id,
                issue__deleted_at__isnull=True,
                issue__is_draft=False,
            )
            .exclude(field__in=["comment", "reaction", "attachment", "link"])
            .select_related("actor", "issue")
            .order_by("-created_at")[:15]
        )
        updates = ProjectUpdate.objects.filter(project_id=project_id).select_related("created_by")[:10]
        row |= {
            "members": [{"role": m.role} | _user(m.member) for m in members],
            "cycles": [
                {
                    "id": str(c.id),
                    "name": c.name,
                    "start_date": _date(c.start_date),
                    "end_date": _date(c.end_date),
                }
                for c in cycles
            ],
            "activity": [
                {
                    "id": str(a.id),
                    "verb": a.verb,
                    "field": a.field,
                    "new_value": (a.new_value or "")[:200] if a.field in ("state", "priority", "name", None) else None,
                    "created_at": a.created_at.isoformat(),
                    "actor": _user(a.actor),
                    "issue": {
                        "id": str(a.issue_id),
                        "sequence_id": a.issue.sequence_id,
                        "name": a.issue.name,
                    }
                    if a.issue_id
                    else None,
                }
                for a in activity
            ],
            "updates": [_update_payload(u) for u in updates],
        }
        return Response(row)


class ProjectPlanningEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="PROJECT")
    def patch(self, request, slug, project_id):
        project = Project.objects.filter(workspace__slug=slug, id=project_id, archived_at__isnull=True).first()
        if not project:
            return _error("Project not found or archived", status.HTTP_404_NOT_FOUND)
        planning = ProjectPlanning.objects.filter(project=project).first() or ProjectPlanning(
            project=project, workspace_id=project.workspace_id
        )
        data = request.data
        try:
            if "state" in data:
                if data["state"] not in dict(ProjectPlanning.STATE_CHOICES):
                    raise ValueError("invalid state")
                planning.state = data["state"]
            if "priority" in data:
                if data["priority"] not in dict(ProjectPlanning.PRIORITY_CHOICES):
                    raise ValueError("invalid priority")
                planning.priority = data["priority"]
            for key in ("start_date", "target_date"):
                present, value = _parse_date(data, key)
                if present:
                    setattr(planning, key, value)
            _check_range(planning.start_date, planning.target_date)
        except ValueError as exc:
            return _error(str(exc))
        try:
            planning.save()
        except IntegrityError:
            return _error("Concurrent update, please retry", status.HTTP_409_CONFLICT)
        return Response(project_rows([str(project.id)], request.user)[0])


class ProjectUpdateEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="PROJECT")
    def get(self, request, slug, project_id):
        updates = ProjectUpdate.objects.filter(project_id=project_id, workspace__slug=slug).select_related(
            "created_by"
        )
        return Response([_update_payload(u) for u in updates[:50]])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="PROJECT")
    def post(self, request, slug, project_id):
        project = Project.objects.filter(workspace__slug=slug, id=project_id, archived_at__isnull=True).first()
        if not project:
            return _error("Project not found or archived", status.HTTP_404_NOT_FOUND)
        health = request.data.get("health")
        if health not in dict(ProjectUpdate.HEALTH_CHOICES):
            return _error("health must be on_track, at_risk or off_track")
        counts = _progress([project.id])[project.id]
        update = ProjectUpdate.objects.create(
            project=project,
            workspace_id=project.workspace_id,
            health=health,
            description=(request.data.get("description") or "")[:5000],
            completed_issues=counts["completed"],
            total_issues=counts["total"] - counts["cancelled"],
        )
        return Response(_update_payload(update), status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="PROJECT")
    def patch(self, request, slug, project_id, update_id):
        update = ProjectUpdate.objects.filter(project_id=project_id, id=update_id).first()
        if not update:
            return _error("Update not found", status.HTTP_404_NOT_FOUND)
        if update.created_by_id != request.user.id:
            return _error("You can only edit your own updates", status.HTTP_403_FORBIDDEN)
        if "health" in request.data:
            if request.data["health"] not in dict(ProjectUpdate.HEALTH_CHOICES):
                return _error("health must be on_track, at_risk or off_track")
            update.health = request.data["health"]
        if "description" in request.data:
            update.description = (request.data.get("description") or "")[:5000]
        update.save()
        return Response(_update_payload(update))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="PROJECT")
    def delete(self, request, slug, project_id, update_id):
        update = ProjectUpdate.objects.filter(project_id=project_id, id=update_id).first()
        if not update:
            return _error("Update not found", status.HTTP_404_NOT_FOUND)
        if update.created_by_id != request.user.id and _project_role(request.user, project_id) != ROLE.ADMIN.value:
            return _error("Only the author or a project admin can delete this update", status.HTTP_403_FORBIDDEN)
        update.delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)
