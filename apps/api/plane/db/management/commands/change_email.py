# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.core.exceptions import ValidationError
from django.core.management import BaseCommand, CommandError
from django.core.validators import validate_email

# Module imports
from plane.authentication.utils.email_change import change_account_email
from plane.db.models import User


class Command(BaseCommand):
    help = "Change the email of a user who can no longer receive mail at the current one, and sign them out"

    def add_arguments(self, parser):
        # Positional arguments
        parser.add_argument("email", type=str, help="current user email")
        parser.add_argument("new_email", type=str, help="new user email")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        new_email = options["new_email"].strip().lower()

        # Raise error if the user is not present
        user = User.objects.filter(email=email).first()
        if not user:
            raise CommandError(f"Error: User with {email} does not exist")

        try:
            validate_email(new_email)
        except ValidationError:
            raise CommandError(f"Error: {new_email} is not a valid email")

        # Also covers a new email that is the same as the current one
        if User.objects.filter(email=new_email).exists():
            raise CommandError(f"Error: {new_email} is already used by an account")

        # The command does not prove the new mailbox. The next code or OAuth sign-in, or password reset, does
        if not change_account_email(user, new_email, is_email_verified=False):
            raise CommandError("Error: The account changed while the command ran, run it again")

        self.stdout.write(self.style.SUCCESS("User email changed successfully"))
        self.stdout.write(
            "The password and API tokens still work. If someone else may have access to the account, also run:\n"
            f"  python manage.py reset_password {new_email}\n"
            "API tokens end when the user next proves the address, for example by signing in with a code. "
            "Those of the admin who set up the instance have to be revoked."
        )
