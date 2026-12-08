# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Point estimates are free text; ``burndown_plot`` called ``float()`` on them and
crashed with ``ValueError: could not convert string to float: 'M = 2'``."""

import pytest

from plane.utils.analytics_plot import _estimate_to_float, sort_data


@pytest.mark.unit
@pytest.mark.parametrize(
    "value, expected",
    [
        ("3", 3.0),
        ("2.5", 2.5),
        (5, 5.0),
        ("M = 2", 0.0),
        ("", 0.0),
        (None, 0.0),
        ("NaN", 0.0),
        ("inf", 0.0),
        ("1e309", 0.0),
    ],
)
def test_estimate_to_float(value, expected):
    assert _estimate_to_float(value) == expected


@pytest.mark.unit
@pytest.mark.parametrize("axis", ["created_at", "completed_at", "start_date", "target_date"])
def test_sort_monthly_analytics_bucket_keys_chronologically(axis):
    buckets = {"2026-10": [10], "-": [0], "2025-12": [12], "2026-2": [2], "2026-9": [9]}

    assert list(sort_data(buckets, axis).items()) == [
        ("2025-12", [12]),
        ("2026-2", [2]),
        ("2026-9", [9]),
        ("2026-10", [10]),
        ("-", [0]),
    ]
