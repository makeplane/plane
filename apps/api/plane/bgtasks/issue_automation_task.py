# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json
import logging
from datetime import timedelta

# Third party imports
from celery import shared_task
from django.db.models import Q

# Django imports
from django.utils import timezone

# Module imports
from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import IntakeIssue, Issue, Project, State
from plane.db.models.intake import IntakeIssueStatus
from plane.utils.exception_logger import log_exception
from plane.utils.issue_blocking import blocked_from_group
from plane.utils.state_rollup import propagate_for_changed_issues
from plane.utils.workflow_settings import effective_setting

logger = logging.getLogger("plane.worker")


@shared_task
def archive_and_close_old_issues():
    archive_old_issues()
    close_old_issues()


def archive_old_issues():
    try:
        # Get all the projects whose archive_in is greater than 0
        projects = Project.objects.filter(archive_in__gt=0)

        for project in projects:
            project_id = project.id
            archive_in = project.archive_in

            # Get all the issues whose updated_at in less that the archive_in month
            issues = Issue.issue_objects.filter(
                Q(
                    project=project_id,
                    archived_at__isnull=True,
                    updated_at__lte=(timezone.now() - timedelta(days=archive_in * 30)),
                    state__group__in=["completed", "cancelled"],
                ),
                Q(issue_cycle__isnull=True)
                | (Q(issue_cycle__cycle__end_date__lt=timezone.now()) & Q(issue_cycle__isnull=False)),
                Q(issue_module__isnull=True)
                | (Q(issue_module__module__target_date__lt=timezone.now()) & Q(issue_module__isnull=False)),
            ).filter(
                Q(issue_intake__status=1)
                | Q(issue_intake__status=-1)
                | Q(issue_intake__status=2)
                | Q(issue_intake__isnull=True)
            )

            # Check if Issues
            if issues:
                # Set the archive time to current time
                archive_at = timezone.now().date()

                issues_to_update = []
                for issue in issues:
                    issue.archived_at = archive_at
                    issues_to_update.append(issue)

                # Bulk Update the issues and log the activity
                if issues_to_update:
                    Issue.objects.bulk_update(issues_to_update, ["archived_at"], batch_size=100)
                    # a bulk update sends no save signal
                    propagate_for_changed_issues([issue.id for issue in issues_to_update])
                    _ = [
                        issue_activity.delay(
                            type="issue.activity.updated",
                            requested_data=json.dumps({"archived_at": str(archive_at), "automation": True}),
                            actor_id=str(project.created_by_id),
                            issue_id=issue.id,
                            project_id=project_id,
                            current_instance=json.dumps({"archived_at": None}),
                            subscriber=False,
                            epoch=int(timezone.now().timestamp()),
                            notification=True,
                        )
                        for issue in issues_to_update
                    ]
        return
    except Exception as e:
        log_exception(e)
        return


def close_old_issues():
    try:
        # Every project is read: a null period inherits the workspace's, so no project is filtered out here
        projects = Project.objects.select_related("default_state", "workspace")

        for project in projects:
            project_id = project.id
            # null inherits the workspace period; 0 is an explicit "off" and stays off
            if project.close_in is None:
                close_in = effective_setting(project.workspace, "auto_close")
            else:
                close_in = project.close_in
            if close_in <= 0:
                continue

            # Get all the issues whose updated_at in less that the close_in month
            issues = Issue.issue_objects.filter(
                Q(
                    project=project_id,
                    archived_at__isnull=True,
                    updated_at__lte=(timezone.now() - timedelta(days=close_in * 30)),
                    state__group__in=["backlog", "unstarted", "started"],
                ),
                Q(issue_cycle__isnull=True)
                | (Q(issue_cycle__cycle__end_date__lt=timezone.now()) & Q(issue_cycle__isnull=False)),
                Q(issue_module__isnull=True)
                | (Q(issue_module__module__target_date__lt=timezone.now()) & Q(issue_module__isnull=False)),
            ).filter(
                Q(issue_intake__status=1)
                | Q(issue_intake__status=-1)
                | Q(issue_intake__status=2)
                | Q(issue_intake__isnull=True)
            )

            # Check if Issues
            if issues:
                if project.default_state is None:
                    close_state = State.objects.filter(group="cancelled").first()
                else:
                    close_state = project.default_state

                # a work item waiting on an open blocker keeps its state, as a manual move would be refused
                blocked = (
                    blocked_from_group([issue.id for issue in issues], close_state.group, project.workspace)
                    if close_state is not None
                    else set()
                )
                issues_to_update = []
                for issue in issues:
                    if str(issue.id) in blocked:
                        continue
                    issue.state = close_state
                    issues_to_update.append(issue)

                # Bulk Update the issues and log the activity
                if issues_to_update:
                    Issue.objects.bulk_update(issues_to_update, ["state"], batch_size=100)
                    [
                        issue_activity.delay(
                            type="issue.activity.updated",
                            requested_data=json.dumps({"closed_to": str(issue.state_id)}),
                            actor_id=str(project.created_by_id),
                            issue_id=issue.id,
                            project_id=project_id,
                            current_instance=None,
                            subscriber=False,
                            epoch=int(timezone.now().timestamp()),
                            notification=True,
                        )
                        for issue in issues_to_update
                    ]
                    # a bulk update sends no save signal; run after the history is queued so a
                    # failure in the rollup cannot drop this batch's activity
                    propagate_for_changed_issues([issue.id for issue in issues_to_update])
        return
    except Exception as e:
        log_exception(e)
        return


@shared_task
def unsnooze_expired_intake_issues():
    """Return intake items whose snooze has lapsed to PENDING.

    ``snoozed_till`` is already the wake-up instant (a picked day is stored as
    its midnight in the project timezone, and Project.save() re-times it if that
    timezone changes), so a plain comparison with now is enough. A bulk
    ``update()`` is fine: nothing listens for SNOOZED -> PENDING.
    """
    try:
        now = timezone.now()
        updated_count = IntakeIssue.objects.filter(status=IntakeIssueStatus.SNOOZED, snoozed_till__lte=now).update(
            status=IntakeIssueStatus.PENDING, snoozed_till=None, updated_at=now
        )
        if updated_count:
            logger.info("unsnooze_expired_intake_issues: returned %d intake issues to pending", updated_count)
        return updated_count
    except Exception as e:
        log_exception(e)
        return 0
