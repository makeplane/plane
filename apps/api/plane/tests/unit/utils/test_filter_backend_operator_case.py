# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""``_validate_structure`` accepts ``or``/``and``/``not`` in any letter case, but
``_evaluate_node`` only matched the lowercase keys. ``{"OR": [...]}`` passed validation,
was treated as a leaf, and produced an empty ``Q()`` that matched every row."""

import pytest
from django.db.models import Q

from plane.utils.filters.filter_backend import ComplexFilterBackend


class _LeafAsQBackend(ComplexFilterBackend):
    """Turns a leaf dict straight into a Q so the tests need no FilterSet or database."""

    def _build_leaf_q(self, leaf_conditions, view, queryset):
        return Q(**leaf_conditions)


URGENT = {"priority": "urgent"}
HIGH = {"priority": "high"}
STARTED = {"state_group": "started"}


def _evaluate(filter_data):
    backend = _LeafAsQBackend()
    backend._validate_structure(filter_data, max_depth=5, current_depth=1)
    return backend._evaluate_node(filter_data, view=None, queryset=None)


@pytest.mark.unit
class TestLogicalOperatorCase:
    @pytest.mark.parametrize("operator", ["or", "OR", "Or"])
    def test_or_in_any_case(self, operator):
        assert _evaluate({operator: [URGENT, HIGH]}) == Q(**URGENT) | Q(**HIGH)

    @pytest.mark.parametrize("operator", ["and", "AND", "And"])
    def test_and_in_any_case(self, operator):
        assert _evaluate({operator: [URGENT, STARTED]}) == Q(**URGENT) & Q(**STARTED)

    @pytest.mark.parametrize("operator", ["not", "NOT", "Not"])
    def test_not_in_any_case(self, operator):
        assert _evaluate({operator: URGENT}) == ~Q(**URGENT)

    def test_nested_mixed_case(self):
        result = _evaluate({"AND": [{"Or": [URGENT, HIGH]}, {"NOT": STARTED}]})
        assert result == (Q(**URGENT) | Q(**HIGH)) & ~Q(**STARTED)

    def test_leaf_without_operator_is_unchanged(self):
        assert _evaluate(URGENT) == Q(**URGENT)
