# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.functions import RandomUUID
from django.db import models
from django.db.models import Q
from django.db.models.expressions import Func


class DatabaseNow(Func):
    """PostgreSQL's now(): the time the current transaction started."""

    function = "now"
    output_field = models.DateTimeField()


class DomainEvent(models.Model):
    """One committed change to a tracked table, written by the row triggers."""

    id = models.BigAutoField(primary_key=True)
    event_id = models.UUIDField(db_default=RandomUUID(), unique=True, editable=False)
    type = models.CharField(max_length=64)
    schema_version = models.SmallIntegerField(default=1, db_default=1)
    occurred_at = models.DateTimeField(db_default=DatabaseNow())
    workspace_id = models.UUIDField()
    project_id = models.UUIDField(null=True, blank=True)
    entity_type = models.CharField(max_length=32)
    entity_id = models.UUIDField()
    actor_type = models.CharField(max_length=16)
    actor_id = models.UUIDField(null=True, blank=True)
    origin = models.CharField(max_length=16)
    previous = models.JSONField(default=dict, blank=True)
    current = models.JSONField(default=dict, blank=True)
    changed_fields = ArrayField(models.TextField(), default=list, blank=True)
    correlation_id = models.UUIDField(null=True, blank=True)
    causation_event_id = models.UUIDField(null=True, blank=True)
    chain_depth = models.SmallIntegerField(default=0, db_default=0)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "domain_events"
        indexes = [
            models.Index(
                fields=["id"],
                condition=Q(published_at__isnull=True),
                name="domain_events_unpublished_idx",
            ),
            models.Index(fields=["occurred_at"], name="domain_events_occurred_at_idx"),
        ]

    def __str__(self):
        return f"{self.type} {self.entity_id}"
