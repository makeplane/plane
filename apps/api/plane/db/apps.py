# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.apps import AppConfig
from django.db import connections
from django.db.models.signals import post_migrate

from plane.events import sql


def sync_domain_event_triggers(sender, using, **kwargs):
    sql.sync(connections[using])


class DbConfig(AppConfig):
    name = "plane.db"

    def ready(self):
        post_migrate.connect(sync_domain_event_triggers, sender=self)
