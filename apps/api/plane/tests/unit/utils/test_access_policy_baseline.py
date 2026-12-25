# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Baseline role matrix for the configurable capabilities (role-access-control design, Task 1)."""

import pytest

from plane.db.models.project import ROLE
from plane.utils.access_policy import BASELINE, CAPABILITIES, Capability, baseline_allowed

ADMIN, MANAGER, MEMBER, GUEST = ROLE.ADMIN.value, ROLE.MANAGER.value, ROLE.MEMBER.value, ROLE.GUEST.value

# (capability, admin, manager, member, guest) -- today's behaviour, as in the design doc.
EXPECTED = [
    (Capability.WORK_ITEM_DELETE, True, True, False, False),
    (Capability.WORK_ITEM_CANCEL_ESTIMATE, True, True, False, False),
    (Capability.WORK_ITEM_RENAME, True, True, False, False),
    (Capability.INTAKE_DECIDE, True, True, False, False),
    (Capability.INTAKE_WITHDRAW_OWN, True, True, True, True),
    (Capability.TIME_LOG_EDIT_OTHERS, True, True, False, False),
    (Capability.PROJECT_CREATE, True, True, True, False),
    (Capability.WORKSPACE_INVITE, True, True, True, False),
    (Capability.WORKSPACE_THEME_MANAGE, True, True, True, False),
    (Capability.PAGE_DELETE, True, False, False, False),
    (Capability.AI_QUOTA_MANAGE, True, False, False, False),
]


@pytest.mark.unit
def test_baseline_matches_design_table():
    for capability, admin, manager, member, guest in EXPECTED:
        assert baseline_allowed(capability, ADMIN) is admin, capability
        assert baseline_allowed(capability, MANAGER) is manager, capability
        assert baseline_allowed(capability, MEMBER) is member, capability
        assert baseline_allowed(capability, GUEST) is guest, capability


@pytest.mark.unit
def test_every_capability_has_all_four_roles():
    assert len(CAPABILITIES) == 21
    assert {row[0] for row in EXPECTED} <= set(CAPABILITIES)
    for capability in CAPABILITIES:
        assert set(BASELINE[capability].keys()) == {ADMIN, MANAGER, MEMBER, GUEST}


@pytest.mark.unit
def test_unknown_capability_is_refused():
    assert baseline_allowed("not.a.capability", ADMIN) is False
