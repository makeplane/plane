# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A user has at most one running timer, whatever the project or workspace."""

from plane.db.models import IssueLogEvent, IssueWorklog, ProjectMember, User
from plane.db.models.project import ROLE
from plane.utils.work_item_history import record_log


def lock_timers_of(user):
    """Make concurrent starts by one user wait for each other. Needs an open transaction."""
    User.objects.select_for_update().filter(pk=user.pk).first()


def _can_be_stopped_by(worklog, user):
    if worklog.issue.deleted_at or worklog.project.deleted_at or worklog.workspace.deleted_at:
        return False
    return ProjectMember.objects.filter(
        project_id=worklog.project_id,
        member=user,
        is_active=True,
        role__in=[ROLE.ADMIN.value, ROLE.MANAGER.value, ROLE.MEMBER.value],
    ).exists()


def running_timer_elsewhere(user, issue, now):
    """The timer the user has to stop before `issue` can be tracked, or None.

    A running timer the user can no longer reach (deleted work item, lost access)
    is paused here, since it would otherwise block every new timer for good.
    """
    others = (
        IssueWorklog.objects.filter(user=user, is_running=True, deleted_at__isnull=True)
        .exclude(issue=issue)
        .select_related("issue", "project", "workspace")
        .order_by("-started_at")
    )
    for worklog in others:
        elapsed = worklog.duration_seconds
        if worklog.started_at:
            elapsed += max(0, int((now - worklog.started_at).total_seconds()))
        if not _can_be_stopped_by(worklog, user):
            worklog.duration_seconds = elapsed
            worklog.is_running = False
            worklog.is_paused = True
            worklog.started_at = None
            worklog.save(update_fields=["duration_seconds", "is_running", "is_paused", "started_at"])
            record_log(worklog.issue, user.pk, IssueLogEvent.TIMER_PAUSED)
            continue
        return {
            "workspace_slug": worklog.workspace.slug,
            "project_id": str(worklog.project_id),
            "issue_id": str(worklog.issue_id),
            "issue_identifier": f"{worklog.project.identifier}-{worklog.issue.sequence_id}",
            "issue_name": worklog.issue.name,
            "elapsed_seconds": elapsed,
        }
    return None
