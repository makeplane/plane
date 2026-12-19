# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json
import logging
from datetime import timedelta

# Third party imports
from celery import shared_task
from django.db.models import Exists, OuterRef, Q

# Django imports
from django.utils import timezone

# Module imports
from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import CycleIssue, IntakeIssue, Issue, ModuleIssue, Project, State
from plane.db.models.intake import IntakeIssueStatus
from plane.utils.exception_logger import log_exception

logger = logging.getLogger("plane.worker")


@shared_task
def archive_and_close_old_issues():
    archive_old_issues()
    close_old_issues()


def archive_old_issues():
    try:
        # Get all the projects whose archive_in is greater than 0
        projects = Project.objects.filter(archive_in__gt=0)

        now = timezone.now()
        for project in projects:
            project_id = project.id
            archive_in = project.archive_in

            # Only live links to unfinished cycles/modules keep an item open.
            # Reverse joins bypass soft-delete managers, so check the link rows directly.
            active_cycle_links = CycleIssue.objects.filter(
                issue=OuterRef("pk"),
                deleted_at__isnull=True,
                cycle__deleted_at__isnull=True,
                cycle__archived_at__isnull=True,
            ).filter(Q(cycle__end_date__isnull=True) | Q(cycle__end_date__gte=now))
            active_module_links = ModuleIssue.objects.filter(
                issue=OuterRef("pk"),
                deleted_at__isnull=True,
                module__deleted_at__isnull=True,
                module__archived_at__isnull=True,
            ).filter(Q(module__target_date__isnull=True) | Q(module__target_date__gte=now))

            # Get all the issues whose updated_at in less that the archive_in month
            issues = (
                Issue.issue_objects.filter(
                    project=project_id,
                    archived_at__isnull=True,
                    updated_at__lte=(now - timedelta(days=archive_in * 30)),
                    state__group__in=["completed", "cancelled"],
                )
                .filter(~Exists(active_cycle_links), ~Exists(active_module_links))
                .filter(
                    Q(issue_intake__status=1)
                    | Q(issue_intake__status=-1)
                    | Q(issue_intake__status=2)
                    | Q(issue_intake__isnull=True)
                )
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
        # Get all the projects whose close_in is greater than 0
        projects = Project.objects.filter(close_in__gt=0).select_related("default_state")

        now = timezone.now()
        for project in projects:
            project_id = project.id
            close_in = project.close_in

            active_cycle_links = CycleIssue.objects.filter(
                issue=OuterRef("pk"),
                deleted_at__isnull=True,
                cycle__deleted_at__isnull=True,
                cycle__archived_at__isnull=True,
            ).filter(Q(cycle__end_date__isnull=True) | Q(cycle__end_date__gte=now))
            active_module_links = ModuleIssue.objects.filter(
                issue=OuterRef("pk"),
                deleted_at__isnull=True,
                module__deleted_at__isnull=True,
                module__archived_at__isnull=True,
            ).filter(Q(module__target_date__isnull=True) | Q(module__target_date__gte=now))

            # Get all the issues whose updated_at in less that the close_in month
            issues = (
                Issue.issue_objects.filter(
                    project=project_id,
                    archived_at__isnull=True,
                    updated_at__lte=(now - timedelta(days=close_in * 30)),
                    state__group__in=["backlog", "unstarted", "started"],
                )
                .filter(~Exists(active_cycle_links), ~Exists(active_module_links))
                .filter(
                    Q(issue_intake__status=1)
                    | Q(issue_intake__status=-1)
                    | Q(issue_intake__status=2)
                    | Q(issue_intake__isnull=True)
                )
            )

            # Check if Issues
            if issues:
                close_state = None
                if project.default_state_id:
                    close_state = State.objects.filter(id=project.default_state_id, project=project).first()
                if close_state is None:
                    close_state = State.objects.filter(project=project, group="cancelled").first()
                if close_state is None:
                    continue

                issues_to_update = []
                for issue in issues:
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
