# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Pattern cache invalidation uses an incremental SCAN, never KEYS, and treats the URL slug literally."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.cache import cache, caches

from plane.utils.cache import invalidate_cache_directly

USER_ID = "11111111-1111-1111-1111-111111111111"


def _request(slug=None):
    kwargs = {"slug": slug} if slug else {}
    return SimpleNamespace(
        user=SimpleNamespace(id=USER_ID, is_anonymous=False), resolver_match=SimpleNamespace(kwargs=kwargs)
    )


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.contract
class TestInvalidateCachePatternScan:
    def test_pattern_invalidation_never_runs_keys(self):
        cache.set("/api/users/me/workspaces/?a=1", "x")
        cache.set("/api/users/me/other/", "y")

        with patch.object(type(caches["default"]), "keys", side_effect=AssertionError("KEYS must not be used")):
            invalidate_cache_directly(path="/api/users/me/workspaces/", user=False, request=_request(), multiple=True)

        assert cache.get("/api/users/me/workspaces/?a=1") is None
        assert cache.get("/api/users/me/other/") == "y"

    def test_url_slug_glob_characters_are_literal(self):
        cache.set(f"/api/workspaces/acme/members/:{USER_ID}", "acme")

        invalidate_cache_directly(
            path="/api/workspaces/:slug/members/",
            url_params=True,
            request=_request(slug="*"),
            multiple=True,
        )

        assert cache.get(f"/api/workspaces/acme/members/:{USER_ID}") == "acme"
