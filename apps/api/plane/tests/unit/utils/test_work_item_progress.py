# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.core.exceptions import ValidationError

from plane.utils.work_item_progress import (
    PROGRESS_CHOICES,
    PROGRESS_VALUES,
    SUB_WORK_ITEM_PROGRESS_MESSAGE,
    progress_rejection_for_sub_work_item,
    validate_work_item_progress,
)


@pytest.mark.unit
class TestProgressValues:
    def test_allowed_values_are_zero_to_hundred_in_steps_of_twenty(self):
        assert PROGRESS_VALUES == (0, 20, 40, 60, 80, 100)

    def test_choices_match_allowed_values(self):
        assert [value for value, _ in PROGRESS_CHOICES] == list(PROGRESS_VALUES)


@pytest.mark.unit
class TestValidateWorkItemProgress:
    @pytest.mark.parametrize("value", [0, 20, 40, 60, 80, 100])
    def test_accepts_allowed_values(self, value):
        validate_work_item_progress(value)

    @pytest.mark.parametrize("value", [-20, 1, 19, 30, 50, 99, 101, 120])
    def test_rejects_values_outside_the_steps(self, value):
        with pytest.raises(ValidationError):
            validate_work_item_progress(value)


@pytest.mark.unit
class TestProgressRejectionForSubWorkItem:
    def test_task_without_parent_may_carry_progress(self):
        assert progress_rejection_for_sub_work_item(60, None) is None

    def test_sub_work_item_without_progress_is_fine(self):
        assert progress_rejection_for_sub_work_item(0, "parent-id") is None

    def test_sub_work_item_with_progress_is_rejected(self):
        assert progress_rejection_for_sub_work_item(20, "parent-id") == SUB_WORK_ITEM_PROGRESS_MESSAGE
