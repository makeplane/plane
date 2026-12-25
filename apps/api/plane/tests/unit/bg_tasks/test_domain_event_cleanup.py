# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Events are kept for thirty days."""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from plane.bgtasks.cleanup_task import delete_domain_events
from plane.db.models import DomainEvent

pytestmark = pytest.mark.unit


def event(age_days):
    return DomainEvent.objects.create(
        type="work_item.created",
        occurred_at=timezone.now() - timedelta(days=age_days),
        workspace_id=uuid.uuid4(),
        entity_type="work_item",
        entity_id=uuid.uuid4(),
        actor_type="SYSTEM",
        origin="system",
    )


@pytest.mark.django_db
def test_old_events_are_removed():
    old, fresh = event(31), event(29)

    delete_domain_events()

    assert list(DomainEvent.objects.values_list("id", flat=True)) == [fresh.id]
    assert old.id != fresh.id
