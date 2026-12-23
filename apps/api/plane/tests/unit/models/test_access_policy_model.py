# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Tables for the instance ceiling and workspace restrictions (role-access-control design, Task 2)."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from plane.db.models import InstanceAccessPolicy, WorkspaceAccessPolicy
from plane.db.models.project import ROLE
from plane.utils.access_policy import Capability


@pytest.mark.unit
@pytest.mark.django_db
def test_instance_policy_rejects_duplicate_capability_and_role():
    InstanceAccessPolicy.objects.create(capability=Capability.WORK_ITEM_DELETE, role=ROLE.MEMBER.value, allowed=False)
    with pytest.raises(IntegrityError), transaction.atomic():
        InstanceAccessPolicy.objects.create(
            capability=Capability.WORK_ITEM_DELETE, role=ROLE.MEMBER.value, allowed=True
        )


@pytest.mark.unit
@pytest.mark.django_db
def test_workspace_policy_rejects_duplicate_per_workspace(workspace):
    WorkspaceAccessPolicy.objects.create(
        workspace=workspace, capability=Capability.WORK_ITEM_DELETE, role=ROLE.GUEST.value, allowed=False
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        WorkspaceAccessPolicy.objects.create(
            workspace=workspace, capability=Capability.WORK_ITEM_DELETE, role=ROLE.GUEST.value, allowed=True
        )


@pytest.mark.unit
@pytest.mark.django_db
def test_policy_rejects_unknown_capability(workspace):
    row = WorkspaceAccessPolicy(workspace=workspace, capability="not.a.code", role=ROLE.MEMBER.value, allowed=False)
    with pytest.raises(ValidationError):
        row.full_clean()
