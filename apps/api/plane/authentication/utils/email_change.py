# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import transaction

# Module imports
from plane.db.models import Session, User


def change_account_email(user, new_email, is_email_verified):
    """
    Save the new email, and whether it was proven, and end every session of the account.

    Both commit together, so the email never changes while a session opened elsewhere keeps using
    the account. Returns False and changes nothing if the account's email or password is no longer
    the one on `user`: the change was confirmed for the account as it was then.
    """
    with transaction.atomic():
        account = User.objects.select_for_update().filter(pk=user.pk, email=user.email, password=user.password)
        if account.first() is None:
            return False
        user.email = new_email
        user.is_email_verified = is_email_verified
        user.save()
        Session.objects.filter(user_id=str(user.id)).delete()
    return True
