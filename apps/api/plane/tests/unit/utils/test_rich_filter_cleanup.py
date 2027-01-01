# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.utils.filters.cleanup import remove_values_from_rich_filters

LABEL = "6f1c2c7e-6a43-4c55-9f1e-2a1e0c9b9d01"
OTHER = "0b8f4f2a-1d0c-4b7e-8a6d-3c5e7f9a1b02"


@pytest.mark.unit
class TestRemoveValuesFromRichFilters:
    def test_single_leaf_with_only_the_removed_id_is_dropped(self):
        result, changed = remove_values_from_rich_filters({"label_id__in": LABEL}, "label_id", [LABEL])
        assert changed is True
        assert result == {}

    def test_other_ids_in_the_same_condition_are_kept(self):
        result, changed = remove_values_from_rich_filters({"label_id__in": f"{OTHER},{LABEL}"}, "label_id", [LABEL])
        assert changed is True
        assert result == {"label_id__in": OTHER}

    def test_list_values_are_supported(self):
        result, changed = remove_values_from_rich_filters({"label_id__in": [LABEL, OTHER]}, "label_id", [LABEL])
        assert changed is True
        assert result == {"label_id__in": [OTHER]}

    def test_nested_groups_are_cleaned_and_empty_groups_dropped(self):
        filters = {
            "and": [
                {"state_group__in": "started"},
                {"or": [{"label_id__in": LABEL}]},
                {"not": {"label_id__exact": LABEL}},
            ]
        }
        result, changed = remove_values_from_rich_filters(filters, "label_id", [LABEL])
        assert changed is True
        assert result == {"and": [{"state_group__in": "started"}]}

    def test_other_fields_with_the_same_id_are_untouched(self):
        filters = {"and": [{"assignee_id__in": LABEL}, {"label_id__in": OTHER}]}
        result, changed = remove_values_from_rich_filters(filters, "label_id", [LABEL])
        assert changed is False
        assert result == filters

    def test_empty_or_invalid_filters_are_returned_as_is(self):
        assert remove_values_from_rich_filters({}, "label_id", [LABEL]) == ({}, False)
        assert remove_values_from_rich_filters(None, "label_id", [LABEL]) == (None, False)
