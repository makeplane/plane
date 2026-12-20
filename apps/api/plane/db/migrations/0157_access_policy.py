# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Written by hand to match the models in plane/db/models/access_policy.py (role-access-control, Task 2).

import uuid

import django.db.models.deletion
import plane.db.models.access_policy
from django.conf import settings
from django.db import migrations, models

ROLE_FIELD_CHOICES = [(20, "Admin"), (18, "Manager"), (15, "Member"), (5, "Guest")]


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0156_workspace_member_workspace_role"),
    ]

    operations = [
        migrations.CreateModel(
            name="InstanceAccessPolicy",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Created At")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Last Modified At")),
                ("deleted_at", models.DateTimeField(blank=True, null=True, verbose_name="Deleted At")),
                (
                    "id",
                    models.UUIDField(
                        db_index=True,
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                        unique=True,
                    ),
                ),
                (
                    "capability",
                    models.CharField(
                        max_length=64,
                        validators=[plane.db.models.access_policy._validate_capability],
                    ),
                ),
                ("role", models.IntegerField(choices=ROLE_FIELD_CHOICES)),
                ("allowed", models.BooleanField(default=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="%(class)s_created_by",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Created By",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="%(class)s_updated_by",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Last Modified By",
                    ),
                ),
            ],
            options={
                "verbose_name": "Instance Access Policy",
                "verbose_name_plural": "Instance Access Policies",
                "db_table": "instance_access_policies",
                "abstract": False,
                "constraints": [
                    models.UniqueConstraint(fields=("capability", "role"), name="instance_access_policy_unique"),
                ],
            },
        ),
        migrations.CreateModel(
            name="WorkspaceAccessPolicy",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Created At")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Last Modified At")),
                ("deleted_at", models.DateTimeField(blank=True, null=True, verbose_name="Deleted At")),
                (
                    "id",
                    models.UUIDField(
                        db_index=True,
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                        unique=True,
                    ),
                ),
                (
                    "capability",
                    models.CharField(
                        max_length=64,
                        validators=[plane.db.models.access_policy._validate_capability],
                    ),
                ),
                ("role", models.IntegerField(choices=ROLE_FIELD_CHOICES)),
                ("allowed", models.BooleanField(default=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="%(class)s_created_by",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Created By",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="%(class)s_updated_by",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Last Modified By",
                    ),
                ),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="access_policies",
                        to="db.workspace",
                    ),
                ),
            ],
            options={
                "verbose_name": "Workspace Access Policy",
                "verbose_name_plural": "Workspace Access Policies",
                "db_table": "workspace_access_policies",
                "abstract": False,
                "constraints": [
                    models.UniqueConstraint(
                        fields=("workspace", "capability", "role"),
                        name="workspace_access_policy_unique",
                    ),
                ],
            },
        ),
    ]
