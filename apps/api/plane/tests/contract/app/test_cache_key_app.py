# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Cached GET responses are stored once per route and user, whatever the query string."""

import pytest
from django.core.cache import cache
from rest_framework import status


@pytest.mark.contract
@pytest.mark.django_db
def test_query_string_does_not_add_cache_entries(session_client, workspace, settings):
    settings.DEBUG = False  # responses are only cached outside DEBUG
    cache.clear()
    url = f"/api/workspaces/{workspace.slug}/labels/"

    for query in ("", "?n=1", "?n=2"):
        assert session_client.get(url + query).status_code == status.HTTP_200_OK

    assert len(cache.keys("*labels*")) == 1
