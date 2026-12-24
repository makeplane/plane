# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import transaction
from django.db.models import Q

from plane.db.models import Issue, IssueRelation
from plane.utils.issue_relation_mapper import get_actual_relation


def create_issue_relations(issue_id, related_issue_ids, relation_type, project, user):
    """Relate ``issue_id`` to the given work items and return the relations that were added.

    Two work items have at most one relation. Work items that are already related to
    ``issue_id``, from either side and with any type, are skipped.
    """
    is_reverse = relation_type in ["blocking", "start_after", "finish_after"]

    with transaction.atomic():
        # Requests that relate the same work items wait for each other. The fixed order avoids deadlocks.
        list(
            Issue.objects.select_for_update(of=("self",), no_key=True)
            .filter(pk__in=[issue_id, *related_issue_ids])
            .order_by("pk")
            .values_list("pk", flat=True)
        )

        already_related = set()
        for pair in IssueRelation.objects.filter(
            Q(issue_id=issue_id, related_issue_id__in=related_issue_ids)
            | Q(related_issue_id=issue_id, issue_id__in=related_issue_ids)
        ).values_list("issue_id", "related_issue_id"):
            already_related.update(pair)

        return IssueRelation.objects.bulk_create(
            [
                IssueRelation(
                    issue_id=related_id if is_reverse else issue_id,
                    related_issue_id=issue_id if is_reverse else related_id,
                    relation_type=get_actual_relation(relation_type),
                    project_id=project.id,
                    workspace_id=project.workspace_id,
                    created_by=user,
                    updated_by=user,
                )
                for related_id in related_issue_ids
                if related_id not in already_related
            ],
            batch_size=10,
            ignore_conflicts=True,
        )
