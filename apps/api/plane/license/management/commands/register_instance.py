# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import secrets
import os
import requests

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone


# Module imports
from plane.license.models import Instance, InstanceAdmin, InstanceEdition
from plane.license.utils.setup_token import get_or_create_setup_token
from plane.license.bgtasks.telemetry_metrics import push_instance_metrics

# Any fixed number that no other pg_advisory_xact_lock call uses
REGISTRATION_LOCK_KEY = 762


class Command(BaseCommand):
    help = "Check if instance in registered else register"

    def add_arguments(self, parser):
        # Positional argument
        parser.add_argument("machine_signature", type=str, help="Machine signature")

    def check_for_current_version(self):
        app_version = os.environ.get("APP_VERSION", "").strip()
        if not app_version:
            self.stdout.write("APP_VERSION is not set; the instance version will be empty")
            return ""
        # Release tags are "v1.5.2"; store "1.5.2", since the admin UI adds the "v".
        return app_version[1:] if app_version[:1] == "v" and app_version[1:2].isdigit() else app_version

    def check_for_latest_version(self, fallback_version):
        try:
            response = requests.get(
                "https://api.github.com/repos/makeplane/plane/releases/latest",
                timeout=10,
            )
            response.raise_for_status()
            data = response.json()
            return data.get("tag_name", fallback_version)
        except Exception:
            self.stdout.write("Error checking for latest version")
            return fallback_version

    def handle(self, *args, **options):
        # Outside the transaction: this can wait for the network
        current_version = self.check_for_current_version()
        latest_version = self.check_for_latest_version(current_version)
        setup_token = None

        with transaction.atomic():
            # API replicas that start together register one after the other, so only the first creates the instance
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [REGISTRATION_LOCK_KEY])

            # Setup locks the same row, so it is either complete here or waits until the token is stored
            instance = Instance.objects.select_for_update().first()

            # If instance is None then register this instance
            if instance is None:
                machine_signature = options.get("machine_signature", "machine-signature")

                if not machine_signature:
                    raise CommandError("Machine signature is required")

                instance = Instance.objects.create(
                    instance_name="Plane Community Edition",
                    instance_id=secrets.token_hex(12),
                    current_version=current_version,
                    latest_version=latest_version,
                    last_checked_at=timezone.now(),
                    is_test=os.environ.get("IS_TEST", "0") == "1",
                    edition=InstanceEdition.PLANE_COMMUNITY.value,
                )

                self.stdout.write(self.style.SUCCESS("Instance registered"))
            else:
                self.stdout.write(self.style.SUCCESS("Instance already registered"))

                # Update the instance details
                instance.last_checked_at = timezone.now()
                instance.current_version = current_version
                instance.latest_version = latest_version
                instance.is_test = os.environ.get("IS_TEST", "0") == "1"
                instance.edition = InstanceEdition.PLANE_COMMUNITY.value
                instance.save()

            # Same condition under which the setup form is open
            if not (instance.is_setup_done or InstanceAdmin.objects.exists()):
                setup_token = get_or_create_setup_token()

        if setup_token:
            # The setup form tells operators to search the log for "Setup token"
            self.stdout.write(f"Setup token for the instance setup form at /god-mode: {setup_token}")

        # Push instance metrics on registration
        push_instance_metrics.delay()

        return
