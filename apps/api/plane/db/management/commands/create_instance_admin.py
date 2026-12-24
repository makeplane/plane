# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.core.management.base import BaseCommand, CommandError

# Module imports
from plane.license.models import Instance, InstanceAdmin
from plane.db.models import User


class Command(BaseCommand):
    help = "Add a new instance admin"

    def add_arguments(self, parser):
        # Positional argument
        parser.add_argument("admin_email", type=str, help="Instance Admin Email")
        parser.add_argument(
            "--force",
            action="store_true",
            help="Add the admin even if their email is not verified, for instances that cannot send email",
        )

    def handle(self, *args, **options):
        admin_email = options.get("admin_email", False)

        if not admin_email:
            raise CommandError("Please provide the email of the admin.")

        user = User.objects.filter(email=admin_email).first()
        if user is None:
            raise CommandError("User with the provided email does not exist.")

        # The newest one, as everywhere else
        instance = Instance.objects.first()

        if InstanceAdmin.objects.filter(user=user, instance=instance).exists():
            raise CommandError("The provided email is already an instance admin.")

        if not user.is_email_verified and not options["force"]:
            raise CommandError(
                "This account's email is not verified. Ask the user to sign in with an emailed code or an OAuth "
                "provider, or to reset their password, then run this command again. "
                "If this instance cannot send email, run it with --force."
            )

        try:
            InstanceAdmin.objects.create(user=user, instance=instance, role=20)
            self.stdout.write(self.style.SUCCESS("Successfully created the admin"))
        except Exception as e:
            self.stderr.write(str(e))
            raise CommandError("Failed to create the instance admin.")
