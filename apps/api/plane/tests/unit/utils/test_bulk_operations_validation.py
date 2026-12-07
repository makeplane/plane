# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import date

import pytest

from plane.app.views.issue.bulk import MAX_BULK_ISSUES, _parse_optional_iso_date, _validate_issue_ids


@pytest.mark.unit
class TestBulkOperationsHelpers:
    def test_validate_issue_ids_rejects_empty_and_over_limit(self):
        ids, err = _validate_issue_ids([])
        assert ids is None
        assert err is not None and err.status_code == 400

        ids, err = _validate_issue_ids([f"id-{i}" for i in range(MAX_BULK_ISSUES + 1)])
        assert ids is None
        assert err is not None and err.status_code == 400

    def test_validate_issue_ids_deduplicates_preserving_order(self):
        ids, err = _validate_issue_ids(["a", "b", "a", "c"])
        assert err is None
        assert ids == ["a", "b", "c"]

    def test_parse_optional_iso_date(self):
        assert _parse_optional_iso_date(None) == (None, True)
        assert _parse_optional_iso_date("") == (None, True)
        assert _parse_optional_iso_date("2026-12-07") == (date(2026, 12, 7), True)
        assert _parse_optional_iso_date("not-a-date") == (None, False)
