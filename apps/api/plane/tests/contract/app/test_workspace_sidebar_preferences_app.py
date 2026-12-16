# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for ``GET /api/workspaces/<slug>/sidebar-preferences/``.

The endpoint creates any missing sidebar preference for the user, then returns
them all. It must do that with one read and at most one insert, not one query
per sidebar key.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status

from plane.db.models import WorkspaceUserPreference

URL = "/api/workspaces/{slug}/sidebar-preferences/"
TABLE = WorkspaceUserPreference._meta.db_table
KEYS = [key for key, _ in WorkspaceUserPreference.UserPreferenceKeys.choices]
PINNED = {"drafts", "your_work", "stickies"}


def _queries(context, verb):
    return [q["sql"] for q in context.captured_queries if q["sql"].startswith(verb) and TABLE in q["sql"]]


@pytest.mark.contract
class TestWorkspaceSidebarPreferences:
    @pytest.mark.django_db
    def test_first_load_creates_missing_preferences_in_one_insert(self, session_client, workspace):
        with CaptureQueriesContext(connection) as context:
            response = session_client.get(URL.format(slug=workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        assert response.data == {
            key: {"is_pinned": key in PINNED, "sort_order": 65535 + i * 10000} for i, key in enumerate(KEYS)
        }
        assert len(_queries(context, "INSERT")) == 1

    @pytest.mark.django_db
    def test_later_loads_read_the_preferences_once(self, session_client, workspace):
        session_client.get(URL.format(slug=workspace.slug))

        with CaptureQueriesContext(connection) as context:
            response = session_client.get(URL.format(slug=workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == set(KEYS)
        # One read to find missing keys, one for the response.
        assert len(_queries(context, "SELECT")) == 2
        assert _queries(context, "INSERT") == []

    @pytest.mark.django_db
    def test_keeps_existing_preferences_and_creates_the_rest(self, session_client, workspace, create_user):
        WorkspaceUserPreference.objects.create(
            workspace=workspace, user=create_user, key="analytics", sort_order=7, is_pinned=True
        )

        response = session_client.get(URL.format(slug=workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        missing = [key for key in KEYS if key != "analytics"]
        assert response.data == {
            "analytics": {"is_pinned": True, "sort_order": 7},
            **{key: {"is_pinned": key in PINNED, "sort_order": 65535 + i * 10000} for i, key in enumerate(missing)},
        }
