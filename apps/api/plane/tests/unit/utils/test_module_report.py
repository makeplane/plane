# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Module progress for the Home project report: the arithmetic, without a database."""

from decimal import Decimal

from plane.utils.module_report import (
    MODULE_STATUSES,
    PRIORITIES,
    STATE_GROUPS,
    build_module_report,
    build_work_item_report,
    progress_percent,
)


def _module(module_id, level="feature", status="in-progress"):
    return {"id": module_id, "name": module_id, "level": level, "status": status, "parent_id": None}


def test_progress_uses_the_attribute_value_when_there_is_one():
    assert progress_percent(Decimal("3"), Decimal("4"), done=1, total=4) == 75


def test_progress_falls_back_to_work_item_count_without_a_value():
    assert progress_percent(None, None, done=1, total=4) == 25


def test_progress_is_zero_for_an_empty_module():
    assert progress_percent(None, None, done=0, total=0) == 0


def test_progress_falls_back_to_count_when_the_value_total_is_zero():
    assert progress_percent(Decimal("0"), Decimal("0"), done=2, total=4) == 50


def test_module_figures_count_only_its_own_work_items():
    report = build_module_report(
        modules=[_module("m1"), _module("m2")],
        module_issues=[("m1", "a"), ("m1", "b"), ("m2", "c")],
        done_ids={"a"},
        values={"a": Decimal("2"), "b": Decimal("2"), "c": Decimal("4")},
    )

    m1 = next(row for row in report["modules"] if row["id"] == "m1")
    assert m1["work_items"] == 2
    assert m1["done_work_items"] == 1
    assert m1["value"] == 4.0
    assert m1["done_value"] == 2.0
    assert m1["progress"] == 50


def test_project_figures_count_a_work_item_once_across_modules():
    report = build_module_report(
        modules=[_module("m1"), _module("m2")],
        module_issues=[("m1", "a"), ("m2", "a"), ("m2", "b")],
        done_ids={"a"},
        values=None,
    )

    assert report["project"]["work_items"] == 2
    assert report["project"]["done_work_items"] == 1
    assert report["project"]["value"] is None
    assert report["project"]["progress"] == 50


def test_value_is_none_when_the_attribute_has_no_value_here():
    report = build_module_report(
        modules=[_module("m1")],
        module_issues=[("m1", "a")],
        done_ids=set(),
        values=None,
    )

    assert report["modules"][0]["value"] is None
    assert report["modules"][0]["done_value"] is None


def test_module_status_counts_every_status_including_zero():
    report = build_module_report(
        modules=[_module("m1", status="completed"), _module("m2", status="completed"), _module("m3", status="paused")],
        module_issues=[],
        done_ids=set(),
        values=None,
    )

    assert set(report["module_status"]) == set(MODULE_STATUSES)
    assert report["module_status"]["completed"] == 2
    assert report["module_status"]["paused"] == 1
    assert report["module_status"]["backlog"] == 0


def test_a_module_without_work_items_has_zero_progress():
    report = build_module_report(
        modules=[_module("empty")],
        module_issues=[],
        done_ids=set(),
        values={},
    )

    assert report["modules"][0]["work_items"] == 0
    assert report["modules"][0]["progress"] == 0


# ---- work items of the project, by state group and by priority ----


def test_work_item_status_counts_every_state_group_even_when_empty():
    report = build_work_item_report([("completed", "high"), ("completed", "low"), ("started", "high")])

    assert list(report["work_item_status"]) == list(STATE_GROUPS)
    assert report["work_item_status"]["completed"] == 2
    assert report["work_item_status"]["started"] == 1
    assert report["work_item_status"]["backlog"] == 0


def test_work_item_priority_rows_carry_count_done_and_progress():
    report = build_work_item_report(
        [("completed", "urgent"), ("started", "urgent"), ("completed", "low"), ("unstarted", "none")]
    )

    assert [row["priority"] for row in report["work_item_priority"]] == list(PRIORITIES)
    urgent = next(row for row in report["work_item_priority"] if row["priority"] == "urgent")
    assert (urgent["work_items"], urgent["done_work_items"], urgent["progress"]) == (2, 1, 50)
    empty = next(row for row in report["work_item_priority"] if row["priority"] == "medium")
    assert (empty["work_items"], empty["done_work_items"], empty["progress"]) == (0, 0, 0)


def test_a_work_item_without_a_priority_counts_as_none():
    report = build_work_item_report([("completed", None), ("started", "")])

    none = next(row for row in report["work_item_priority"] if row["priority"] == "none")
    assert none["work_items"] == 2
    assert none["done_work_items"] == 1


def test_no_work_items_gives_empty_figures():
    report = build_work_item_report([])

    assert sum(report["work_item_status"].values()) == 0
    assert all(row["work_items"] == 0 and row["progress"] == 0 for row in report["work_item_priority"])
