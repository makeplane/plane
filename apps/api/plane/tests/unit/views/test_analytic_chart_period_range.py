# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Tests for the monthly buckets built by the advance analytics chart endpoints when
``chart_period_range`` is set.

The buckets are keyed by ``TruncMonth``, that is by the first day of the month, but
the loop that fills them used to start from the raw ``start_date``. With a start date
in the middle of a month the first bucket was never matched and came back as zeros,
and with a start day of 29 to 31 the ``replace(month=...)`` step raised ``ValueError``.
Both endpoints now normalise the start date to the first of the month first.
"""

from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from plane.app.views.analytic.advance import AdvanceAnalyticsChartEndpoint
from plane.app.views.analytic.project_analytics import ProjectAdvanceAnalyticsChartEndpoint

ADVANCE_MODULE = "plane.app.views.analytic.advance"
PROJECT_MODULE = "plane.app.views.analytic.project_analytics"


class FakeQuerySet:
    """Minimal stand-in for the Issue queryset.

    Every chained call returns the same object and iteration yields the rows the
    test handed in, so the test exercises the month loop rather than the ORM.
    """

    def __init__(self, rows):
        self._rows = rows
        # Every filter() call is recorded so a test can check the date bounds the
        # endpoint actually applied, not just the buckets it ended up with.
        self.filter_calls = []

    def __iter__(self):
        return iter(self._rows)

    def filter(self, *args, **kwargs):
        self.filter_calls.append(kwargs)
        return self

    def select_related(self, *args, **kwargs):
        return self

    def prefetch_related(self, *args, **kwargs):
        return self

    def annotate(self, *args, **kwargs):
        return self

    def values(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self


def _month_rows(*rows):
    return [{"month": month, "created_count": created, "completed_count": completed} for month, created, completed in rows]


def _keys(chart):
    return [bucket["key"] for bucket in chart["data"]]


def _applied_filters(queryset):
    """Merge every recorded filter() call into one dict of lookups."""
    merged = {}
    for call in queryset.filter_calls:
        merged.update(call)
    return merged


def _advance_chart(rows, chart_period_range):
    view = AdvanceAnalyticsChartEndpoint()
    view.filters = {"base_filters": {}, "chart_period_range": chart_period_range}
    view._workspace_slug = "test-workspace"

    issue_manager = MagicMock()
    queryset = FakeQuerySet(rows)
    issue_manager.filter.return_value = queryset
    workspace = MagicMock()
    workspace.created_at.date.return_value = date(2026, 1, 1)

    with patch(f"{ADVANCE_MODULE}.Issue") as issue_model, patch(f"{ADVANCE_MODULE}.Workspace") as workspace_model:
        issue_model.issue_objects = issue_manager
        workspace_model.objects.get.return_value = workspace
        return view.work_item_completion_chart(), queryset


def _project_chart(rows, chart_period_range):
    view = ProjectAdvanceAnalyticsChartEndpoint()
    view.filters = {"base_filters": {}, "chart_period_range": chart_period_range}
    view._workspace_slug = "test-workspace"

    issue_manager = MagicMock()
    queryset = FakeQuerySet(rows)
    issue_manager.filter.return_value = queryset
    project = MagicMock()
    project.created_at.date.return_value = date(2026, 1, 1)

    with patch(f"{PROJECT_MODULE}.Issue") as issue_model, patch(f"{PROJECT_MODULE}.Project") as project_model:
        issue_model.issue_objects = issue_manager
        project_model.objects.filter.return_value.first.return_value = project
        return view.work_item_completion_chart(project_id="project-id"), queryset


@pytest.mark.unit
@pytest.mark.parametrize("build_chart", [_advance_chart, _project_chart], ids=["advance", "project"])
def test_mid_month_start_counts_into_the_right_month_bucket(build_chart):
    """A start date inside a month must not drop that month's rows on the floor."""
    rows = _month_rows((date(2026, 3, 1), 3, 1), (date(2026, 4, 1), 2, 0))

    chart, queryset = build_chart(rows, (date(2026, 3, 15), date(2026, 4, 30)))

    applied = _applied_filters(queryset)
    assert applied["created_at__date__gte"] == date(2026, 3, 15), "the raw start date must reach the query unchanged"
    assert applied["created_at__date__lte"] == date(2026, 4, 30)

    keys = _keys(chart)
    assert keys[0] == "2026-03-01", "the first bucket must be the month that holds the start date"
    assert "2026-03-15" not in keys, "buckets are keyed by month, never by the raw start day"

    march = next(bucket for bucket in chart["data"] if bucket["key"] == "2026-03-01")
    assert march["created_issues"] == 3
    assert march["completed_issues"] == 1

    april = next(bucket for bucket in chart["data"] if bucket["key"] == "2026-04-01")
    assert april["created_issues"] == 2
    assert april["completed_issues"] == 0


@pytest.mark.unit
@pytest.mark.parametrize("build_chart", [_advance_chart, _project_chart], ids=["advance", "project"])
def test_start_day_after_the_28th_returns_the_full_month_sequence(build_chart):
    """A start day of 29 to 31 used to raise ValueError when the loop advanced a month."""
    rows = _month_rows((date(2026, 1, 1), 1, 0), (date(2026, 2, 1), 4, 2))

    chart, _ = build_chart(rows, (date(2026, 1, 31), date(2026, 2, 28)))

    keys = _keys(chart)
    assert keys[0] == "2026-01-01"
    assert keys[1] == "2026-02-01"
    assert all(key.endswith("-01") for key in keys), "every bucket key must be the first of its month"

    january = chart["data"][0]
    assert january["created_issues"] == 1
    assert chart["data"][1]["created_issues"] == 4
    assert chart["data"][1]["completed_issues"] == 2


@pytest.mark.unit
@pytest.mark.parametrize("build_chart", [_advance_chart, _project_chart], ids=["advance", "project"])
def test_month_without_rows_still_gets_a_zero_bucket(build_chart):
    """Months with no rows stay in the sequence with zero counts."""
    rows = _month_rows((date(2026, 1, 1), 2, 1))

    chart, _ = build_chart(rows, (date(2026, 1, 20), date(2026, 3, 31)))

    keys = _keys(chart)
    assert keys[:3] == ["2026-01-01", "2026-02-01", "2026-03-01"]

    february = chart["data"][1]
    assert february["created_issues"] == 0
    assert february["completed_issues"] == 0
