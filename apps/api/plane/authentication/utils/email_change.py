# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import transaction

# Module imports
from plane.db.models import Session


def change_account_email(user, new_email):
    """
    Save the new email and end every session of the account.

    Both commit together, so the email never changes while a session opened elsewhere keeps using
    the account.
    """
    user.email = new_email
    with transaction.atomic():
        user.save()
        Session.objects.filter(user_id=str(user.id)).delete()
