# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from decimal import Decimal

import pytest

from plane.utils.estimate_accuracy import Reading, build_estimate_accuracy, classify


def number(text):
    try:
        amount = Decimal(text)
    except ArithmeticError:
        amount = None
    return Reading(label=text, amount=amount, key=None)


def category(label, key):
    return Reading(label=label, amount=None, key=key)


def items(*pairs):
    return [
        {"id": str(index), "name": f"item {index}", "sequence_id": index, "estimate": estimate, "spend": spend}
        for index, (estimate, spend) in enumerate(pairs, start=1)
    ]


def numbers(*pairs):
    return items(*[tuple(number(text) if text is not None else None for text in pair) for pair in pairs])


@pytest.mark.unit
class TestBuildEstimateAccuracy:
    def test_time_tolerance_boundaries(self):
        report = build_estimate_accuracy("time", numbers(("10", "12"), ("10", "12.01"), ("10", "8"), ("10", "7.99")))

        assert (report["accurate"], report["over"], report["under"]) == (2, 1, 1)
        assert report["accurate_percent"] == 50

    def test_points_need_the_same_value(self):
        report = build_estimate_accuracy("points", numbers(("13", "13"), ("13", "8")))

        assert (report["accurate"], report["over"], report["under"]) == (1, 0, 1)
        assert report["total_deviation_percent"] == -19

    def test_percentages_round_half_away_from_zero(self):
        # 1 of 8 accurate is 12.5%; a total of -0.5% has to read -1, not 0
        eighth = build_estimate_accuracy("points", numbers(("1", "1"), *[("1", "2")] * 7))
        half = build_estimate_accuracy("points", numbers(("200", "199")))

        assert eighth["accurate_percent"] == 13
        assert half["total_deviation_percent"] == -1

    def test_categories_compare_by_scale_order(self):
        report = build_estimate_accuracy(
            "categories", items((category("S", 2), category("S", 2)), (category("S", 2), category("L", 4)))
        )

        assert (report["accurate"], report["over"], report["under"]) == (1, 1, 0)
        assert report["total_deviation_percent"] is None
        assert report["by_estimate"][0]["average_spend"] is None
        assert report["largest_misses"][0]["steps"] == 2
        assert report["largest_misses"][0]["deviation_percent"] is None

    def test_unmeasurable_items_are_counted_apart(self):
        report = build_estimate_accuracy("points", numbers((None, "3"), ("0", "3"), ("XL", "3"), ("5", None)))

        assert report["completed"] == 4
        assert report["without_estimate"] == 3
        assert report["without_spend"] == 1
        assert report["measured"] == 0
        assert report["accurate_percent"] is None
        assert report["total_deviation_percent"] is None
        assert report["by_estimate"] == [] and report["largest_misses"] == []

    def test_a_spend_of_zero_is_measured_and_a_spend_that_is_not_a_number_is_not(self):
        report = build_estimate_accuracy("points", numbers(("5", "0"), ("5", "?"), ("5", "NaN")))

        assert report["measured"] == 1 and report["under"] == 1
        assert report["without_spend"] == 2

    def test_by_estimate_and_largest_misses_are_ordered(self):
        report = build_estimate_accuracy(
            "points",
            numbers(("13", "5"), ("13", "8"), ("3", "5"), ("5", "8"), ("3", "13"), ("5", "5"), ("3", "21")),
        )

        assert [row["label"] for row in report["by_estimate"]] == ["3", "5", "13"]
        assert report["by_estimate"][2] == {
            "label": "13",
            "items": 2,
            "accurate": 0,
            "over": 0,
            "under": 2,
            "average_spend": 6.5,
        }
        # six misses, the five biggest relative to their estimate, biggest first
        assert [miss["deviation_percent"] for miss in report["largest_misses"]] == [600, 333, 67, -62, 60]
        assert report["largest_misses"][0] == {
            "id": "7",
            "name": "item 7",
            "sequence_id": 7,
            "estimate": "3",
            "spend": "21",
            "deviation_percent": 600,
            "steps": None,
        }


@pytest.mark.unit
@pytest.mark.parametrize(
    "estimate, spend, expected",
    [
        (None, number("3"), "without_estimate"),
        (number("3"), None, "without_spend"),
        (number("10"), number("12"), "accurate"),
        (number("10"), number("13"), "over"),
        (number("10"), number("7"), "under"),
    ],
)
def test_classify_one_item(estimate, spend, expected):
    assert classify("time", estimate, spend) == expected
