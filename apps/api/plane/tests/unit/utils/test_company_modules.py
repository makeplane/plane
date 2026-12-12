# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Whether a module is at risk of missing its due date."""

from datetime import date, timedelta

import pytest

from plane.utils.company_modules import module_verdict

TODAY = date(2026, 12, 10)


def _in(days):
    return TODAY + timedelta(days=days)


@pytest.mark.parametrize(
    "open_count, ages, target, start, expected",
    [
        (3, [], _in(-1), None, ("late", 1)),
        # due today is not late: there is one day left
        (1, [1] * 30, _in(0), None, None),
        # 14 open at 10 a month take 42 days, and 13 are left
        (14, [1] * 10, date(2026, 12, 22), None, ("over_pace", 29)),
        (13, [2] * 30, _in(12), None, None),
        (2, [], _in(29), None, ("nothing_delivered", 30)),
        (2, [], _in(30), None, None),
        # deliveries older than the window do not count
        (2, [30], _in(29), None, ("nothing_delivered", 30)),
        # started 10 days ago: the window is 10 days, so 10 open take 20 days
        (10, [3] * 5 + [15] * 20, _in(19), _in(-10), None),
        (11, [3] * 5, _in(19), _in(-10), ("over_pace", 2)),
        (5, [], _in(4), _in(-6), None),
        (5, [], _in(4), _in(3), None),
        (5, [], _in(-1), _in(-6), ("late", 1)),
        (0, [], _in(-30), None, None),
    ],
)
def test_module_verdict(open_count, ages, target, start, expected):
    assert module_verdict(open_count, ages, target, start, TODAY) == expected
