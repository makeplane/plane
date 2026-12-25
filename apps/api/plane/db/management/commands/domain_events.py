# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.core.management.base import BaseCommand
from django.db import connection

from plane.events import sql


class Command(BaseCommand):
    help = "Install or drop the domain-event triggers."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("install", "drop"))

    def handle(self, *args, **options):
        action = options["action"]
        if action == "install":
            sql.install(connection)
        else:
            sql.drop(connection)
        self.stdout.write(self.style.SUCCESS(f"Domain event triggers: {action}"))
