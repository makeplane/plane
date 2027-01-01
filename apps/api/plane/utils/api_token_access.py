# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from datetime import timedelta

# Django imports
from django.db import transaction
from django.utils import timezone

# Third party imports
from rest_framework.exceptions import PermissionDenied

# Module imports
from plane.db.models import APIToken, APITokenRevocation, APITokenWorkspaceAccess, Workspace, WorkspaceMember

# A busy token does not need a write on every request to keep its last used time useful
LAST_USED_INTERVAL = timedelta(minutes=1)


def enforce_workspace_access(token, user, slug):
    """Reject a token revoked for the workspace, otherwise record that it was used there."""
    now = timezone.now()
    access = APITokenWorkspaceAccess.objects.filter(token__token=token, workspace__slug=slug).first()

    if access is None:
        # A request to a workspace the owner can't access must not show up for that workspace's admins
        if not WorkspaceMember.objects.filter(member=user, workspace__slug=slug, is_active=True).exists():
            return
        access, _ = APITokenWorkspaceAccess.objects.get_or_create(
            token=APIToken.objects.get(token=token),
            workspace=Workspace.objects.get(slug=slug),
            defaults={"last_used": now},
        )

    if not access.is_active:
        raise PermissionDenied("This API token has been revoked for this workspace")

    if access.last_used is None or now - access.last_used > LAST_USED_INTERVAL:
        APITokenWorkspaceAccess.objects.filter(pk=access.pk).update(last_used=now)


def _record(tokens, reason, revoked_by, workspace=None):
    APITokenRevocation.objects.bulk_create(
        APITokenRevocation(
            token=token,
            token_label=token.label,
            owner_id=token.user_id,
            workspace=workspace,
            revoked_by=revoked_by,
            reason=reason,
        )
        for token in tokens
    )


@transaction.atomic
def revoke_everywhere(tokens, reason, revoked_by):
    """Turn off the active tokens in the queryset for every workspace."""
    active = list(tokens.filter(is_active=True).select_for_update(of=("self",)))
    APIToken.objects.filter(pk__in=[token.pk for token in active]).update(is_active=False, updated_at=timezone.now())
    _record(active, reason, revoked_by)


def block_unused_tokens(user_id, workspace):
    """Block the user's tokens that were never used in the workspace, so they can't start later.

    These rows have no last use, so they stay out of the admin list and need no revocation record.
    """
    used = APITokenWorkspaceAccess.objects.filter(workspace=workspace).values("token_id")
    APITokenWorkspaceAccess.objects.bulk_create(
        [
            APITokenWorkspaceAccess(token=token, workspace=workspace, is_active=False)
            for token in APIToken.objects.filter(user_id=user_id).exclude(id__in=used)
        ],
        ignore_conflicts=True,
    )


@transaction.atomic
def revoke_in_workspace(access, workspace, reason, revoked_by):
    """Block the tokens behind the access rows in one workspace. They keep working elsewhere."""
    active = list(
        access.filter(workspace=workspace, is_active=True).select_related("token").select_for_update(of=("self",))
    )
    APITokenWorkspaceAccess.objects.filter(pk__in=[row.pk for row in active]).update(
        is_active=False, updated_at=timezone.now()
    )
    _record([row.token for row in active], reason, revoked_by, workspace)
