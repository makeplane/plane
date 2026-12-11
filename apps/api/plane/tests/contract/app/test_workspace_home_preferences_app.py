# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for ``GET /api/workspaces/<slug>/home-preferences/``.

The endpoint creates any missing home widget preference for the user, then
returns them all. It must do that with one read and at most one insert, not
one query per widget key.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status

from plane.db.models import WorkspaceHomePreference

URL = "/api/workspaces/{slug}/home-preferences/"
TABLE = WorkspaceHomePreference._meta.db_table


def _queries(context, verb):
    return [q["sql"] for q in context.captured_queries if q["sql"].startswith(verb) and TABLE in q["sql"]]


def _sort_orders(workspace, user):
    return dict(WorkspaceHomePreference.objects.filter(workspace=workspace, user=user).values_list("key", "sort_order"))


@pytest.mark.contract
class TestWorkspaceHomePreferences:
    @pytest.mark.django_db
    def test_first_load_creates_missing_preferences_in_one_insert(self, session_client, workspace, create_user):
        with CaptureQueriesContext(connection) as context:
            response = session_client.get(URL.format(slug=workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        assert {item["key"] for item in response.data} == {"quick_links", "recents", "my_stickies"}
        assert _sort_orders(workspace, create_user) == {"quick_links": 999, "recents": 998, "my_stickies": 997}
        assert len(_queries(context, "INSERT")) == 1

    @pytest.mark.django_db
    def test_later_loads_read_the_preferences_once(self, session_client, workspace, create_user):
        session_client.get(URL.format(slug=workspace.slug))

        with CaptureQueriesContext(connection) as context:
            response = session_client.get(URL.format(slug=workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 3
        # One read to find missing keys, one for the response.
        assert len(_queries(context, "SELECT")) == 2
        assert _queries(context, "INSERT") == []

    @pytest.mark.django_db
    def test_keeps_existing_preferences_and_creates_the_rest(self, session_client, workspace, create_user):
        WorkspaceHomePreference.objects.create(
            workspace=workspace, user=create_user, key="recents", sort_order=5, is_enabled=False
        )

        response = session_client.get(URL.format(slug=workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        assert _sort_orders(workspace, create_user) == {"quick_links": 999, "recents": 5, "my_stickies": 998}
        recents = WorkspaceHomePreference.objects.get(workspace=workspace, user=create_user, key="recents")
        assert recents.is_enabled is False
