# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.app.serializers import CommentReactionSerializer as AppCommentReactionSerializer
from plane.app.serializers import IssueReactionSerializer as AppIssueReactionSerializer
from plane.space.serializer.issue import CommentReactionSerializer as SpaceCommentReactionSerializer
from plane.space.serializer.issue import IssueReactionSerializer as SpaceIssueReactionSerializer

SERIALIZERS = [
    AppIssueReactionSerializer,
    AppCommentReactionSerializer,
    SpaceIssueReactionSerializer,
    SpaceCommentReactionSerializer,
]


@pytest.mark.unit
@pytest.mark.parametrize("serializer_class", SERIALIZERS)
class TestReactionValidation:
    @pytest.mark.parametrize("value", ["constructor", "__proto__", "toString", "", "12a", "1-", "-1", "12345678"])
    def test_rejects_non_code_point_values(self, serializer_class, value):
        serializer = serializer_class(data={"reaction": value})
        serializer.is_valid()
        assert "reaction" in serializer.errors

    @pytest.mark.parametrize("value", ["128077", "128104-8205-128187"])
    def test_accepts_code_points(self, serializer_class, value):
        serializer = serializer_class(data={"reaction": value})
        serializer.is_valid()
        assert "reaction" not in serializer.errors
