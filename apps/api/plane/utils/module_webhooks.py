# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from plane.bgtasks.webhook_task import webhook_activity
from plane.db.models import ModuleIssue


def module_relation_snapshot(project, issue_ids):
    """Read active module associations in the validated request's project."""
    snapshot = {str(issue_id): set() for issue_id in issue_ids}
    if not snapshot:
        return snapshot
    relations = ModuleIssue.objects.filter(
        project_id=project.id,
        workspace_id=project.workspace_id,
        issue_id__in=snapshot,
    ).values_list("issue_id", "module_id")
    for issue_id, module_id in relations:
        snapshot[str(issue_id)].add(str(module_id))
    return snapshot


def send_module_relation_webhooks(project, before, actor_id, origin):
    """Queue one work-item update for each actual module membership change.

    Dedicated module endpoints do not pass through model_activity. Compare
    database snapshots so duplicate additions, ignored IDs and repeated removals
    do not become false webhook updates.
    """
    after = module_relation_snapshot(project, before)
    for issue_id, previous in before.items():
        current = after[issue_id]
        if previous == current:
            continue
        webhook_activity.delay(
            event="issue",
            verb="updated",
            field="modules",
            old_value=sorted(previous),
            new_value=sorted(current),
            actor_id=str(actor_id),
            slug=project.workspace.slug,
            current_site=origin,
            event_id=issue_id,
            old_identifier=None,
            new_identifier=None,
        )
