# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Add the rules that ship with the engine, switched off."""

# Django imports
from django.db import migrations

# Module imports
from plane.utils.workflow_rules.catalog import BUILTIN_RULES


def seed(apps, schema_editor):
    WorkflowRule = apps.get_model("db", "WorkflowRule")
    for rule in BUILTIN_RULES:
        fields = {key: value for key, value in rule.items() if key != "code"}
        WorkflowRule.objects.get_or_create(code=rule["code"], deleted_at__isnull=True, defaults=fields)


def unseed(apps, schema_editor):
    codes = [rule["code"] for rule in BUILTIN_RULES]
    apps.get_model("db", "WorkflowRule").objects.filter(code__in=codes).delete()


class Migration(migrations.Migration):
    dependencies = [("db", "0162_workflow_engine")]

    operations = [migrations.RunPython(seed, unseed)]
