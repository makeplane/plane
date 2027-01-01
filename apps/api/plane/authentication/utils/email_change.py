# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json

# Django imports
from django.core.cache import cache
from django.db import transaction

# Module imports
from plane.authentication.utils.account_claim import end_unverified_access, is_setup_admin
from plane.db.models import Session, User


def email_change_code_keys(user, new_email):
    """
    Cache keys of the codes sent to the new and to the current address.

    A special prefix distinguishes them from regular magic signin. They bind each code to the
    user and the new address, and the second one also to the address it was sent to.
    """
    return (
        f"magic_email_update_{user.id}_{new_email}",
        f"magic_email_update_current_{user.id}_{user.email}_{new_email}",
    )


def is_code_live(key, code):
    """Whether the code is still the one stored under `key`."""
    stored = cache.get(key)
    return bool(stored) and json.loads(stored).get("token") == code


def is_current_address_code_live(email, new_email, code):
    """Whether the code sent to the account's current address can still confirm the change."""
    user = User.objects.filter(email=email).first()
    if user is None:
        return False
    return is_code_live(email_change_code_keys(user, new_email)[1], code)


def change_account_email(user, new_email, is_email_verified):
    """
    Save the new email, and whether it was proven, and end every session of the account.

    Both commit together, so the email never changes while a session opened elsewhere keeps using
    the account. Returns False and changes nothing if the account's email or password is no longer
    the one on `user`: the change was confirmed for the account as it was then.
    """
    with transaction.atomic():
        account = User.objects.select_for_update().filter(pk=user.pk, email=user.email, password=user.password).first()
        if account is None:
            return False
        user.email = new_email
        user.is_email_verified = is_email_verified
        # Only these fields: the rest of `user` may be older than the row. User.save() rotates the token
        user.save(update_fields=["email", "is_email_verified", "updated_at", "token", "token_updated_at"])
        Session.objects.filter(user_id=str(user.id)).delete()
        # The first proof of a mailbox also ends API tokens, with the same exemption as on sign-in
        first_proof = is_email_verified and not account.is_email_verified
        if first_proof and not is_setup_admin(user):
            end_unverified_access(user)
    return True
