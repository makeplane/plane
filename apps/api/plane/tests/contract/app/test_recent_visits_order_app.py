# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status

from plane.bgtasks.recent_visited_task import recent_visited_task
from plane.db.models import UserRecentVisit


@pytest.mark.contract
@pytest.mark.django_db
def test_reopened_item_moves_to_the_top_of_recents(session_client, create_user, workspace):
    first, second = uuid4(), uuid4()
    for hours_ago, entity_identifier in ((2, first), (1, second)):
        recent_visited_task("issue", entity_identifier, create_user.id, None, workspace.slug)
        seen_at = timezone.now() - timedelta(hours=hours_ago)
        UserRecentVisit.objects.filter(entity_identifier=entity_identifier).update(
            created_at=seen_at, visited_at=seen_at
        )

    recent_visited_task("issue", first, create_user.id, None, workspace.slug)

    response = session_client.get(f"/api/workspaces/{workspace.slug}/recent-visits/")
    assert response.status_code == status.HTTP_200_OK
    assert [str(row["entity_identifier"]) for row in response.data] == [str(first), str(second)]
