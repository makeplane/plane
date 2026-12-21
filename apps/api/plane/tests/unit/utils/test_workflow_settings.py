# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

import pytest

from plane.utils.workflow_settings import (
    effective_setting,
    set_instance_default,
    set_workspace_override,
    setting_source,
)


@pytest.mark.unit
@pytest.mark.django_db
def test_workspace_override_beats_instance_default(workspace, create_user):
    set_instance_default("auto_close", 3, create_user)
    set_workspace_override(workspace, "auto_close", 6, create_user)
    assert effective_setting(workspace, "auto_close") == 6
    assert setting_source(workspace, "auto_close") == "workspace"


@pytest.mark.unit
@pytest.mark.django_db
def test_instance_default_applies_without_override(workspace, create_user):
    set_instance_default("auto_close", 3, create_user)
    assert effective_setting(workspace, "auto_close") == 3
    assert setting_source(workspace, "auto_close") == "instance"


@pytest.mark.unit
@pytest.mark.django_db
def test_catalog_default_applies_without_any_row(workspace):
    assert effective_setting(workspace, "auto_close") == 0
    assert setting_source(workspace, "auto_close") == "default"


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.parametrize("bad", [13, -1, "abc", True, 2.5])
def test_months_out_of_range_or_wrong_type_is_refused(workspace, create_user, bad):
    with pytest.raises(ValueError):
        set_workspace_override(workspace, "auto_close", bad, create_user)
    assert effective_setting(workspace, "auto_close") == 0


@pytest.mark.unit
@pytest.mark.django_db
def test_blocked_gate_cannot_be_written(workspace, create_user):
    with pytest.raises(ValueError):
        set_workspace_override(workspace, "blocked_gate", False, create_user)


@pytest.mark.unit
@pytest.mark.django_db
def test_unknown_key_is_refused(workspace, create_user):
    with pytest.raises(ValueError):
        set_workspace_override(workspace, "not_a_key", 1, create_user)


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.parametrize("bad", [{}, {"enabled": "yes"}, {"enabled": True, "x": 1}, True])
def test_state_rollup_value_must_be_the_enabled_shape(workspace, create_user, bad):
    with pytest.raises(ValueError):
        set_workspace_override(workspace, "state_rollup", bad, create_user)


@pytest.mark.unit
@pytest.mark.django_db
def test_a_second_instance_default_for_the_same_key_is_refused(create_user):
    from django.db import IntegrityError, transaction

    set_instance_default("auto_close", 3, create_user)
    with pytest.raises(IntegrityError), transaction.atomic():
        from plane.db.models import WorkflowSetting

        WorkflowSetting.objects.create(workspace=None, key="auto_close", value=4)


@pytest.mark.unit
@pytest.mark.django_db
def test_a_workspace_override_survives_a_later_change_to_the_instance_default(workspace, create_user):
    set_workspace_override(workspace, "auto_close", 6, create_user)
    set_instance_default("auto_close", 3, create_user)
    set_instance_default("auto_close", 9, create_user)
    assert effective_setting(workspace, "auto_close") == 6
    assert setting_source(workspace, "auto_close") == "workspace"
