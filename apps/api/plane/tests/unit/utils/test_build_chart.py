# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.utils.build_chart import process_grouped_data


@pytest.mark.unit
def test_estimate_point_key_zero_is_not_grouped_as_none():
    data = [
        {"key": "high", "display_name": "high", "group_key": 0, "group_name": "0", "count": 5},
        {"key": "high", "display_name": "high", "group_key": None, "group_name": None, "count": 3},
        {"key": "high", "display_name": "high", "group_key": 1, "group_name": "1", "count": 2},
    ]

    response, schema = process_grouped_data(data)

    assert response == [{"key": "high", "name": "high", "count": 10, "0": 5, "none": 3, "1": 2}]
    assert schema == {"0": "0", "none": "None", "1": "1"}


@pytest.mark.unit
def test_estimate_point_key_zero_on_x_axis_keeps_its_own_bucket():
    data = [
        {"key": 0, "display_name": "0", "group_key": "high", "group_name": "high", "count": 5},
        {"key": None, "display_name": None, "group_key": "high", "group_name": "high", "count": 3},
    ]

    response, _ = process_grouped_data(data)

    assert [row["key"] for row in response] == [0, "none"]
