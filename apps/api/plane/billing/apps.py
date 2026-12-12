# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.apps import AppConfig


class BillingConfig(AppConfig):
    name = "plane.billing"
    label = "billing"
    verbose_name = "Projia Billing"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # Connects the post_save receiver that grants default flags to new plans.
        from plane.billing import signals  # noqa: F401
