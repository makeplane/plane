# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from plane.db.models import APIToken, Session
from plane.license.models import InstanceAdmin


def is_setup_admin(user):
    """Whether the user is the instance admin created by the setup form, not one promoted later.

    Setup only runs while the instance has no admin, so its admin has the oldest row.
    Soft-deleted rows count until they are purged, so the next admin does not take over the exemption.
    """
    first_admin = InstanceAdmin.all_objects.order_by("created_at").first()
    return first_admin is not None and first_admin.deleted_at is None and first_admin.user_id == user.id


def end_unverified_access(user):
    """End every session and API token of an account whose mailbox was just proven for the first time.

    Anyone can sign up with a password for an email they don't own, so whatever access existed while
    the account was unverified may belong to someone else. Call it after the new password is saved.
    """
    Session.objects.filter(user_id=str(user.id)).delete()
    APIToken.objects.filter(user=user, is_active=True).update(is_active=False)
