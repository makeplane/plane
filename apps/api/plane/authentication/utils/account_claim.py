# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from plane.db.models import APIToken, Session
from plane.license.models import InstanceAdmin


def is_setup_admin(user):
    """Whether the user is the instance admin created by the setup form.

    Admins added in another way, or by a version that did not record this yet, do not count.
    """
    return InstanceAdmin.objects.filter(user=user, is_setup_admin=True).exists()


def end_unverified_access(user):
    """End every session and API token of an account whose mailbox was just proven for the first time.

    Anyone can sign up with a password for an email they don't own, so whatever access existed while
    the account was unverified may belong to someone else. Call it after the new password is saved.
    """
    Session.objects.filter(user_id=str(user.id)).delete()
    APIToken.objects.filter(user=user, is_active=True).update(is_active=False)
