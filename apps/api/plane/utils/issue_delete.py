# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.utils import timezone

from plane.bgtasks.deletion_task import soft_delete_related_objects
from plane.bgtasks.outbox_task import enqueue_outbox_task, outbox_atomic
from plane.db.models import Issue


def detach_sub_issues_not_created_by(issue_id, user_id):
    """Detach the sub-work items under ``issue_id`` that ``user_id`` did not create.

    Deleting a work item soft-deletes its whole sub-work-item tree. Members can re-parent any work
    item, so a creator who is not a project admin could otherwise delete other people's work items by
    nesting them under their own. A detached item keeps its own sub-work items.
    """
    seen = {issue_id}
    frontier = [issue_id]
    while frontier:
        children = Issue.objects.filter(parent_id__in=frontier)
        children.exclude(created_by_id=user_id).update(parent=None, updated_at=timezone.now())
        frontier = [i for i in children.values_list("id", flat=True) if i not in seen]
        seen.update(frontier)


def delete_issue(issue, user_id, is_admin):
    """Soft-delete ``issue`` and its sub-work items and drafts. Unless ``user_id`` is an admin, only
    the ones they created go with it. Returns whether this call deleted it."""
    with outbox_atomic():
        if not is_admin:
            detach_sub_issues_not_created_by(issue.id, user_id)
        # Update by primary key so the live-row check stays on the outer WHERE.
        # A joined update compiles to a subquery, and PostgreSQL would not recheck
        # deleted_at after waiting on a concurrent delete.
        deleted_at = timezone.now()
        deleted = Issue.objects.filter(pk=issue.pk).update(deleted_at=deleted_at, updated_at=deleted_at)
        if deleted:
            # QuerySet.update skips SoftDeleteModel.delete(), so queue the same cascade.
            enqueue_outbox_task(
                soft_delete_related_objects,
                issue._meta.app_label,
                issue._meta.model_name,
                issue.pk,
                sub_issues_created_by=None if is_admin else user_id,
            )
    return bool(deleted)
