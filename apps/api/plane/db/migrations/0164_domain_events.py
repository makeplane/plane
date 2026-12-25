# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import django.contrib.postgres.fields
from django.contrib.postgres.functions import RandomUUID
from django.db import migrations, models
from django.db.models import Q

import plane.db.models.domain_event


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0163_seed_workflow_rules"),
    ]

    operations = [
        migrations.CreateModel(
            name="DomainEvent",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                (
                    "event_id",
                    models.UUIDField(
                        db_default=RandomUUID(), editable=False, unique=True
                    ),
                ),
                ("type", models.CharField(max_length=64)),
                ("schema_version", models.SmallIntegerField(db_default=1, default=1)),
                (
                    "occurred_at",
                    models.DateTimeField(
                        db_default=plane.db.models.domain_event.DatabaseNow()
                    ),
                ),
                ("workspace_id", models.UUIDField()),
                ("project_id", models.UUIDField(blank=True, null=True)),
                ("entity_type", models.CharField(max_length=32)),
                ("entity_id", models.UUIDField()),
                ("actor_type", models.CharField(max_length=16)),
                ("actor_id", models.UUIDField(blank=True, null=True)),
                ("origin", models.CharField(max_length=16)),
                ("previous", models.JSONField(blank=True, default=dict)),
                ("current", models.JSONField(blank=True, default=dict)),
                (
                    "changed_fields",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.TextField(), blank=True, default=list
                    ),
                ),
                ("correlation_id", models.UUIDField(blank=True, null=True)),
                ("causation_event_id", models.UUIDField(blank=True, null=True)),
                ("chain_depth", models.SmallIntegerField(db_default=0, default=0)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "domain_events",
                "indexes": [
                    models.Index(
                        condition=Q(published_at__isnull=True),
                        fields=["id"],
                        name="domain_events_unpublished_idx",
                    ),
                    models.Index(
                        fields=["occurred_at"],
                        name="domain_events_occurred_at_idx",
                    ),
                ],
            },
        ),
    ]
