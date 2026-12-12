# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

# Module imports
from plane.db.models import Workspace
from plane.utils.demo_seed import seed_demo_data, seed_demo_extras


class Command(BaseCommand):
    help = "Create demo projects with 120 days of work, to try out the dashboards and reports"

    def add_arguments(self, parser):
        parser.add_argument("--workspace", required=True, help="Slug of the workspace to fill")
        parser.add_argument(
            "--extras-only",
            action="store_true",
            help="Only add the demo teams, cost and categories attributes and hourly rates to a filled workspace",
        )

    def handle(self, *args, **options):
        workspace = Workspace.objects.filter(slug=options["workspace"]).first()
        if workspace is None:
            raise CommandError(f"No workspace with the slug '{options['workspace']}'.")
        if options["extras_only"]:
            seed_demo_extras(workspace, workspace.owner, timezone.now())
            self.stdout.write(self.style.SUCCESS("The demo extras are in place."))
            return
        try:
            counts = seed_demo_data(workspace, workspace.owner, timezone.now())
        except ValueError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS(", ".join(f"{name}: {count}" for name, count in counts.items())))
