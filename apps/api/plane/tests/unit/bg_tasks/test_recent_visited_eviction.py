# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Recents keep the 20 items the user opened last, not the 20 they opened first."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

from plane.bgtasks.recent_visited_task import recent_visited_task
from plane.db.models import UserRecentVisit


def _add_visits(workspace, user, count):
    """Create visits oldest first; visited_at is auto_now, so it is set with update()."""
    now = timezone.now()
    visits = []
    for index in range(count):
        visit = UserRecentVisit.objects.create(
            workspace=workspace, user=user, entity_name="issue", entity_identifier=uuid4()
        )
        seen_at = now - timedelta(hours=count - index)
        UserRecentVisit.objects.filter(pk=visit.pk).update(created_at=seen_at, visited_at=seen_at)
        visits.append(visit)
    return visits


@pytest.mark.unit
@pytest.mark.django_db
class TestRecentVisitEviction:
    def test_full_list_drops_the_least_recently_visited_item(self, workspace, create_user):
        visits = _add_visits(workspace, create_user, 20)
        # The item opened first is opened again, so the second one is now the stalest.
        recent_visited_task("issue", visits[0].entity_identifier, create_user.id, None, workspace.slug)

        recent_visited_task("issue", uuid4(), create_user.id, None, workspace.slug)

        kept = set(UserRecentVisit.objects.filter(user=create_user).values_list("pk", flat=True))
        assert visits[0].pk in kept
        assert visits[1].pk not in kept
        assert len(kept) == 20
